#!/usr/bin/env python3
"""
Family Recipe App
A CLI app to store, organize, and share family recipes.
"""

import json
import os
import sys
from datetime import datetime

DATA_FILE = os.path.join(os.path.dirname(__file__), "recipes.json")

CATEGORIES = [
    "Breakfast",
    "Lunch",
    "Dinner",
    "Appetizer",
    "Soup & Salad",
    "Side Dish",
    "Dessert",
    "Snack",
    "Beverage",
    "Other",
]


# ---------------------------------------------------------------------------
# Data helpers
# ---------------------------------------------------------------------------

def load_recipes() -> list[dict]:
    if not os.path.exists(DATA_FILE):
        return []
    with open(DATA_FILE, "r") as f:
        return json.load(f)


def save_recipes(recipes: list[dict]) -> None:
    with open(DATA_FILE, "w") as f:
        json.dump(recipes, f, indent=2)


def next_id(recipes: list[dict]) -> int:
    return max((r["id"] for r in recipes), default=0) + 1


# ---------------------------------------------------------------------------
# Display helpers
# ---------------------------------------------------------------------------

def divider(char="─", width=60) -> str:
    return char * width


def print_recipe(recipe: dict, compact: bool = False) -> None:
    print(divider())
    print(f"  [{recipe['id']}] {recipe['name']}")
    print(f"  Category : {recipe['category']}")
    print(f"  By       : {recipe['contributor']}")
    print(f"  Servings : {recipe['servings']}")
    if compact:
        return
    print(f"  Added    : {recipe['date_added']}")
    if recipe.get("notes"):
        print(f"  Notes    : {recipe['notes']}")
    print()
    print("  INGREDIENTS")
    for ing in recipe["ingredients"]:
        print(f"    • {ing}")
    print()
    print("  INSTRUCTIONS")
    for i, step in enumerate(recipe["instructions"], 1):
        print(f"    {i}. {step}")
    print(divider())


def print_recipe_list(recipes: list[dict]) -> None:
    if not recipes:
        print("  (no recipes found)")
        return
    print(divider())
    print(f"  {'ID':<5} {'Name':<30} {'Category':<18} {'By'}")
    print(divider("─"))
    for r in recipes:
        print(f"  {r['id']:<5} {r['name']:<30} {r['category']:<18} {r['contributor']}")
    print(divider())


# ---------------------------------------------------------------------------
# Recipe operations
# ---------------------------------------------------------------------------

def prompt_recipe(existing: dict | None = None) -> dict | None:
    """Interactively collect recipe fields. Returns None if user aborts."""

    def ask(prompt: str, default: str = "") -> str:
        suffix = f" [{default}]" if default else ""
        val = input(f"  {prompt}{suffix}: ").strip()
        return val if val else default

    print("\n  (Press Enter to keep existing value, Ctrl+C to cancel)\n")

    try:
        name = ask("Recipe name", existing["name"] if existing else "")
        if not name:
            print("  Name is required.")
            return None

        contributor = ask("Family member / contributor", existing.get("contributor", "") if existing else "")

        print(f"\n  Categories: {', '.join(f'{i+1}={c}' for i, c in enumerate(CATEGORIES))}")
        current_cat = existing.get("category", "Other") if existing else "Other"
        cat_input = ask(f"Category (name or number)", current_cat)
        if cat_input.isdigit():
            idx = int(cat_input) - 1
            category = CATEGORIES[idx] if 0 <= idx < len(CATEGORIES) else "Other"
        else:
            category = cat_input if cat_input in CATEGORIES else "Other"

        servings = ask("Servings", str(existing.get("servings", "4")) if existing else "4")

        print("\n  Enter ingredients one per line. Blank line when done.")
        if existing:
            print("  (existing ingredients will be replaced if you enter any)")
        ingredients: list[str] = []
        while True:
            ing = input("    > ").strip()
            if not ing:
                break
            ingredients.append(ing)
        if not ingredients and existing:
            ingredients = existing["ingredients"]
        if not ingredients:
            print("  At least one ingredient is required.")
            return None

        print("\n  Enter instructions one step per line. Blank line when done.")
        if existing:
            print("  (existing steps will be replaced if you enter any)")
        instructions: list[str] = []
        while True:
            step = input("    > ").strip()
            if not step:
                break
            instructions.append(step)
        if not instructions and existing:
            instructions = existing["instructions"]
        if not instructions:
            print("  At least one instruction step is required.")
            return None

        notes = ask("Notes (optional)", existing.get("notes", "") if existing else "")

    except KeyboardInterrupt:
        print("\n  Cancelled.")
        return None

    return {
        "name": name,
        "contributor": contributor,
        "category": category,
        "servings": servings,
        "ingredients": ingredients,
        "instructions": instructions,
        "notes": notes,
    }


# ---------------------------------------------------------------------------
# Menu actions
# ---------------------------------------------------------------------------

def add_recipe(recipes: list[dict]) -> None:
    print("\n=== Add New Recipe ===")
    data = prompt_recipe()
    if data is None:
        return
    data["id"] = next_id(recipes)
    data["date_added"] = datetime.now().strftime("%Y-%m-%d")
    recipes.append(data)
    save_recipes(recipes)
    print(f"\n  ✓ Recipe '{data['name']}' added (ID {data['id']}).")


def view_recipe(recipes: list[dict]) -> None:
    print("\n=== View Recipe ===")
    rid = input("  Enter recipe ID (or part of name to search): ").strip()
    if not rid:
        return
    if rid.isdigit():
        matches = [r for r in recipes if r["id"] == int(rid)]
    else:
        matches = [r for r in recipes if rid.lower() in r["name"].lower()]
    if not matches:
        print("  No recipe found.")
        return
    for r in matches:
        print_recipe(r)


def list_recipes(recipes: list[dict]) -> None:
    print("\n=== All Recipes ===")
    print_recipe_list(recipes)


def search_recipes(recipes: list[dict]) -> None:
    print("\n=== Search Recipes ===")
    query = input("  Search (name, contributor, or ingredient): ").strip().lower()
    if not query:
        return
    results = [
        r for r in recipes
        if query in r["name"].lower()
        or query in r["contributor"].lower()
        or any(query in ing.lower() for ing in r["ingredients"])
    ]
    print(f"\n  Found {len(results)} result(s) for '{query}':")
    print_recipe_list(results)


def filter_by_category(recipes: list[dict]) -> None:
    print("\n=== Filter by Category ===")
    print(f"  {', '.join(f'{i+1}. {c}' for i, c in enumerate(CATEGORIES))}")
    choice = input("  Choose category number: ").strip()
    if not choice.isdigit() or not (1 <= int(choice) <= len(CATEGORIES)):
        print("  Invalid choice.")
        return
    cat = CATEGORIES[int(choice) - 1]
    results = [r for r in recipes if r["category"] == cat]
    print(f"\n  {cat} recipes ({len(results)}):")
    print_recipe_list(results)


def edit_recipe(recipes: list[dict]) -> None:
    print("\n=== Edit Recipe ===")
    rid = input("  Enter recipe ID to edit: ").strip()
    if not rid.isdigit():
        print("  Please enter a numeric ID.")
        return
    matches = [r for r in recipes if r["id"] == int(rid)]
    if not matches:
        print("  Recipe not found.")
        return
    existing = matches[0]
    print_recipe(existing)
    data = prompt_recipe(existing)
    if data is None:
        return
    existing.update(data)
    save_recipes(recipes)
    print(f"\n  ✓ Recipe '{existing['name']}' updated.")


def delete_recipe(recipes: list[dict]) -> None:
    print("\n=== Delete Recipe ===")
    rid = input("  Enter recipe ID to delete: ").strip()
    if not rid.isdigit():
        print("  Please enter a numeric ID.")
        return
    matches = [r for r in recipes if r["id"] == int(rid)]
    if not matches:
        print("  Recipe not found.")
        return
    recipe = matches[0]
    confirm = input(f"  Delete '{recipe['name']}'? (y/N): ").strip().lower()
    if confirm != "y":
        print("  Cancelled.")
        return
    recipes.remove(recipe)
    save_recipes(recipes)
    print(f"  ✓ Recipe '{recipe['name']}' deleted.")


def show_stats(recipes: list[dict]) -> None:
    print("\n=== Recipe Stats ===")
    print(f"  Total recipes : {len(recipes)}")
    if not recipes:
        return
    by_cat: dict[str, int] = {}
    by_contributor: dict[str, int] = {}
    for r in recipes:
        by_cat[r["category"]] = by_cat.get(r["category"], 0) + 1
        by_contributor[r["contributor"]] = by_contributor.get(r["contributor"], 0) + 1
    print("\n  By category:")
    for cat, count in sorted(by_cat.items(), key=lambda x: -x[1]):
        print(f"    {cat:<20} {count}")
    print("\n  By contributor:")
    for person, count in sorted(by_contributor.items(), key=lambda x: -x[1]):
        print(f"    {person:<20} {count}")


# ---------------------------------------------------------------------------
# Main menu
# ---------------------------------------------------------------------------

MENU = [
    ("List all recipes",        list_recipes),
    ("View / look up recipe",   view_recipe),
    ("Add new recipe",          add_recipe),
    ("Edit recipe",             edit_recipe),
    ("Delete recipe",           delete_recipe),
    ("Search recipes",          search_recipes),
    ("Filter by category",      filter_by_category),
    ("Stats",                   show_stats),
    ("Quit",                    None),
]


def main() -> None:
    print("\n" + "=" * 60)
    print("          FAMILY RECIPE APP")
    print("=" * 60)

    recipes = load_recipes()
    print(f"  {len(recipes)} recipe(s) loaded.\n")

    while True:
        print("\n  MENU")
        for i, (label, _) in enumerate(MENU, 1):
            print(f"    {i}. {label}")
        choice = input("\n  Choose an option: ").strip()
        if not choice.isdigit() or not (1 <= int(choice) <= len(MENU)):
            print("  Invalid choice, try again.")
            continue
        label, action = MENU[int(choice) - 1]
        if action is None:
            print("\n  Goodbye!\n")
            sys.exit(0)
        action(recipes)


if __name__ == "__main__":
    main()
