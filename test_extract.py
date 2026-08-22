"""Live fingerprint extraction through whichever LLM provider is configured."""
import json
from dejavu import llm
from dejavu.fingerprint import extract

print("provider:", llm.active_provider())
print()

cases = [
    dict(label="structural async bug (python)",
         context="Scraper that fans out requests with asyncio.gather",
         error_text="RuntimeError: Session is closed",
         resolution="Moved the `async with aiohttp.ClientSession()` block to wrap the "
                    "gather call instead of exiting before the tasks awaited.",
         failed_attempts=["wrapped each task in try/except", "added asyncio.sleep(1)"]),
    dict(label="one-off typo (should be REJECTED by triage)",
         context="Editing a settings file",
         error_text="NameError: name 'Tru' is not defined",
         resolution="Typo — wrote Tru instead of True.",
         failed_attempts=[]),
]

for c in cases:
    label = c.pop("label")
    fp = extract(**c)
    verdict = "KEEP" if fp["reusability"] >= 0.35 else "NOT WORTH REMEMBERING"
    print("=" * 68)
    print(label)
    print("=" * 68)
    print(f"  title        : {fp['title']}")
    print(f"  root cause   : {fp['root_cause_category']}   domain: {fp['domain']}")
    print(f"  entities     : {', '.join(fp['entities'])}")
    print(f"  trigger      : {fp['trigger_condition']}")
    print(f"  generality   : {fp['generality']}   severity: {fp['severity']}")
    print(f"  reusability  : {fp['reusability']:.2f}  -> {verdict}")
    print(f"  because      : {fp['reusability_reason']}")
    print()
