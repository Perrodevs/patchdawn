"""Check four local planning and test-design prompts on synthetic boundary cases."""

import json

from continuum_code.agents.subagents import (
    OUTPUT_LIMIT,
    SECONDS,
    deadline,
    messages_for,
)
from continuum_code.agents.team import suggested_cases, test_prompt
from continuum_code.models.providers import Model, ask

SOURCE = "# cambio manual\ndef envio(importe):\n    return 5 if importe == 25 else 0\n"
RULES = {
    "menor que": [5, 0, 0],
    "menor o igual que": [5, 5, 0],
    "mayor que": [0, 0, 5],
    "mayor o igual que": [0, 5, 5],
}


def exercise():
    model = Model()
    matched = 0
    for rule, outputs in RULES.items():
        goal = (
            f"Cobra 5 si el importe es {rule} 25 y 0 en otro caso. "
            f"Para 24 se espera {outputs[0]}. Conserva el comentario."
        )
        print(goal, flush=True)
        plan = ask(
            model,
            messages_for("plan", "envio.py", SOURCE, goal),
            review_only=True,
            output_limit=OUTPUT_LIMIT,
        )
        print(plan["reply"])
        result = ask(
            model,
            test_prompt("envio.py", goal),
            review_only=True,
            design_cases=True,
            output_limit=OUTPUT_LIMIT,
        )
        print(suggested_cases(result))
        for amount, expected in zip((24, 25, 26), outputs, strict=True):
            # Compare the structured values, never the explanation or generated code.
            if any(
                json.loads(item["args"]) == [amount]
                and item["expected"].strip() == str(expected)
                for item in result["cases"]
            ):
                matched += 1
            else:
                print(f"Missing el caso correcto para {amount} → {expected}")
    print(f"{matched}/12 ejemplos correctos · review los planes manualmente")
    return matched == 12


if __name__ == "__main__":
    with deadline(SECONDS):
        passed = exercise()
    raise SystemExit(0 if passed else 1)
