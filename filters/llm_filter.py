"""LLM-based job filtering using Ollama (free, local)."""

import json
import asyncio
from typing import Optional, List
from ollama import AsyncClient
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn

from models.job import Job

console = Console()

FILTER_PROMPT_TEMPLATE = """You are a job relevance evaluator. Analyze the following job posting for a candidate with this profile:

CANDIDATE PROFILE:
- Max Experience: {max_yoe} years
- Target Roles: {target_roles}
- Core Skills: {skills}
- Preferred Locations: {locations}

JOB POSTING:
Title: {title}
Company: {company}
Location: {location}
Description: {description}

EVALUATE AND RESPOND IN STRICT JSON FORMAT (no markdown, no extra text):
{{
    "is_relevant": true/false,
    "yoe_required": "extracted YOE requirement as string (e.g., '0-2 years', '1-3 years') or 'Not specified'",
    "match_score": 0-100,
    "reason": "one line explanation",
    "key_requirements": "comma-separated top 5 requirements from JD"
}}

RULES:
1. is_relevant = true ONLY if:
   - YOE required is ≤ {max_yoe} years OR not specified/entry level/fresher friendly
   - Role aligns with the candidate's target roles or skills
   - Location matches candidate's preferences or is Remote
2. match_score: 80-100 = perfect fit, 60-79 = good fit, 40-59 = stretch, below 40 = poor fit
3. Be strict about YOE - if JD requires more than {max_yoe} years, mark is_relevant = false
4. If description is empty or too short, base evaluation on title only and set match_score lower

RESPOND ONLY WITH THE JSON OBJECT:"""


class LLMFilter:
    def __init__(self, config: dict):
        self.config = config
        self.llm_config = config["llm"]
        self.client = AsyncClient(host=self.llm_config["base_url"])
        self.model = self.llm_config["model"]
        self.max_yoe = config["profile"]["max_yoe"]
        self.preferred_skills = config.get("preferred_skills", [])
        self.target_roles = config.get("target_roles", [])
        self.locations = config.get("locations", [])

    def _build_prompt(self, job: Job) -> str:
        """Build the evaluation prompt from config."""
        return FILTER_PROMPT_TEMPLATE.format(
            max_yoe=self.max_yoe,
            target_roles=", ".join(self.target_roles[:8]),
            skills=", ".join(self.preferred_skills[:12]),
            locations=", ".join(self.locations[:6]),
            title=job.title,
            company=job.company,
            location=job.location,
            description=job.description[:2000],
        )

    async def filter_jobs(self, jobs: List[Job]) -> List[Job]:
        """Filter jobs using LLM evaluation."""
        filtered: List[Job] = []

        # First pass: quick keyword filter (skip obvious mismatches)
        pre_filtered = self._quick_filter(jobs)
        console.print(f"[dim]Quick filter: {len(jobs)} → {len(pre_filtered)} jobs[/dim]")

        # Second pass: LLM evaluation
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("{task.completed}/{task.total}"),
            console=console,
        ) as progress:
            task = progress.add_task("[cyan]LLM evaluating jobs...", total=len(pre_filtered))

            # Process in batches to avoid overwhelming Ollama
            batch_size = 3
            for i in range(0, len(pre_filtered), batch_size):
                batch = pre_filtered[i:i + batch_size]
                results = await asyncio.gather(
                    *[self._evaluate_job(job) for job in batch],
                    return_exceptions=True,
                )

                for job, result in zip(batch, results):
                    if isinstance(result, Exception):
                        console.print(f"[dim]LLM error for {job.title}: {result}[/dim]")
                        continue
                    if result:
                        filtered.append(result)

                    progress.update(task, advance=len(batch))

        # Sort by match score (highest first)
        filtered.sort(key=lambda j: j.match_score, reverse=True)
        return filtered

    def _quick_filter(self, jobs: List[Job]) -> List[Job]:
        """Fast keyword-based pre-filter before LLM."""
        filtered = []
        exclude_keywords = [kw.lower() for kw in self.config.get("exclude_keywords", [])]

        for job in jobs:
            # Skip if title has exclusion keywords
            title_lower = job.title.lower()
            if any(kw in title_lower for kw in exclude_keywords):
                continue
            # Also check hardcoded senior patterns
            if self._is_senior_role(title_lower):
                continue
            # Skip duplicates (same title + company)
            if any(
                f.title == job.title and f.company == job.company
                for f in filtered
            ):
                continue
            filtered.append(job)
        return filtered

    def _is_senior_role(self, title_lower: str) -> bool:
        """Check for common senior-level patterns."""
        patterns = [
            "senior", "sr.", "lead", "principal", "staff",
            "director", "vp", "head", "architect", "10+",
        ]
        return any(p in title_lower for p in patterns)

    async def _evaluate_job(self, job: Job) -> Optional[Job]:
        """Evaluate a single job using LLM."""
        prompt = self._build_prompt(job)

        try:
            response = await self.client.chat(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                options={"temperature": self.llm_config["temperature"]},
            )

            # Parse LLM response
            content = response["message"]["content"].strip()

            # Try to extract JSON from response
            evaluation = self._parse_llm_response(content)

            if not evaluation:
                return None

            if evaluation.get("is_relevant", False):
                job.match_score = evaluation.get("match_score", 50)
                job.yoe_required = evaluation.get("yoe_required", "Not specified")
                job.key_requirements = evaluation.get("key_requirements", "")
                return job

        except Exception as e:
            # If Ollama is not running, provide helpful message
            if "Connection" in str(e):
                console.print("[red]Cannot connect to Ollama. Make sure it's running: ollama serve[/red]")
                raise
            return None

        return None

    def _parse_llm_response(self, content: str) -> Optional[dict]:
        """Parse JSON from LLM response (handles common formatting issues)."""
        # Try direct parse
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            pass

        # Try extracting JSON from markdown code blocks
        if "```" in content:
            try:
                json_str = content.split("```")[1]
                if json_str.startswith("json"):
                    json_str = json_str[4:]
                return json.loads(json_str.strip())
            except (json.JSONDecodeError, IndexError):
                pass

        # Try finding JSON object in text
        try:
            start = content.index("{")
            end = content.rindex("}") + 1
            return json.loads(content[start:end])
        except (ValueError, json.JSONDecodeError):
            pass

        return None
