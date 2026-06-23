"""
Interactive setup wizard for Job Hunter Agent.
Run this once after cloning to configure your preferences.
"""

import yaml
import os
import shutil


def main():
    print("=" * 60)
    print("🔍 JOB HUNTER AGENT - Setup Wizard")
    print("=" * 60)
    print("\nThis will configure the agent for YOUR job search.\n")

    # Load default config
    with open("config.yaml", "r") as f:
        config = yaml.safe_load(f)

    # Profile
    print("─── YOUR PROFILE ───")
    config["profile"]["name"] = input("Your name: ").strip() or config["profile"]["name"]
    config["profile"]["email"] = input("Your email (for Google Sheets sharing): ").strip() or config["profile"]["email"]
    config["profile"]["location"] = input("Your city, country: ").strip() or config["profile"]["location"]

    max_yoe = input("Max years of experience you're targeting (default: 2): ").strip()
    if max_yoe:
        config["profile"]["max_yoe"] = int(max_yoe)

    # Target roles
    print("\n─── TARGET ROLES ───")
    print("Enter job titles you're looking for (comma-separated):")
    print("Example: Software Engineer, Data Analyst, Product Manager")
    roles_input = input("> ").strip()
    if roles_input:
        config["target_roles"] = [r.strip() for r in roles_input.split(",") if r.strip()]

    # Skills
    print("\n─── YOUR SKILLS ───")
    print("Enter your key skills (comma-separated):")
    print("Example: python, javascript, sql, react, machine learning")
    skills_input = input("> ").strip()
    if skills_input:
        config["preferred_skills"] = [s.strip().lower() for s in skills_input.split(",") if s.strip()]

    # Locations
    print("\n─── PREFERRED LOCATIONS ───")
    print("Enter preferred job locations (comma-separated):")
    print("Example: Remote, Bengaluru, Mumbai, Delhi")
    locations_input = input("> ").strip()
    if locations_input:
        config["locations"] = [l.strip() for l in locations_input.split(",") if l.strip()]

    # Job sources
    print("\n─── JOB SOURCES ───")
    linkedin = input("Enable LinkedIn scraping? (Y/n): ").strip().lower()
    config["sources"]["linkedin"]["enabled"] = linkedin != "n"

    indeed = input("Enable Indeed scraping? (Y/n): ").strip().lower()
    config["sources"]["indeed"]["enabled"] = indeed != "n"

    country = input("Indeed country (default: india): ").strip().lower()
    if country:
        config["sources"]["indeed"]["country"] = country

    # LLM model
    print("\n─── LLM MODEL ───")
    print("Available models (must be installed via 'ollama pull <model>'):")
    print("  1. llama3.1:8b  (recommended - good accuracy, ~5GB)")
    print("  2. llama3.2:3b  (faster, less accurate, ~2GB)")
    print("  3. mistral:7b   (alternative, ~4GB)")
    model_choice = input("Choose model (1/2/3, default: 1): ").strip()
    if model_choice == "2":
        config["llm"]["model"] = "llama3.2:3b"
    elif model_choice == "3":
        config["llm"]["model"] = "mistral:7b"

    # Google Sheets
    print("\n─── GOOGLE SHEETS (Optional) ───")
    sheet_name = input("Google Sheet name (default: 'Job Applications Tracker'): ").strip()
    if sheet_name:
        config["google_sheets"]["spreadsheet_name"] = sheet_name

    # Save config
    with open("config.yaml", "w") as f:
        yaml.dump(config, f, default_flow_style=False, sort_keys=False, allow_unicode=True)

    # Create .env if not exists
    if not os.path.exists(".env"):
        shutil.copy(".env.example", ".env")
        print("\n✓ Created .env file (add your credentials if needed)")

    # Create credentials dir
    os.makedirs("credentials", exist_ok=True)

    print("\n" + "=" * 60)
    print("✅ Setup complete! Your config has been saved.")
    print("=" * 60)
    print("\nNext steps:")
    print("  1. Install dependencies:  pip install -r requirements.txt")
    print("  2. Install Playwright:    playwright install chromium")
    print("  3. Install Ollama model:  ollama pull " + config["llm"]["model"])
    print("  4. Start Ollama:          ollama serve")
    print("  5. Run the agent:         python main.py")
    print("\nOptional: Set up Google Sheets (see README.md for instructions)")
    print()


if __name__ == "__main__":
    main()
