---
description: Start the isolated lab, run one attack and show what ForgeGuard decided
argument-hint: "[naive|insider|stealthy]"
---
Load the `forgeguard-lab-safety` skill first. Lab only: never point anything at a real address.

1. `docker compose up -d --build` and wait until `replay` and `forgeguard` are running.
2. Wait for the warm-up (2 minutes), then run
   `docker compose --profile attack run --rm injector attack --url opc.tcp://replay:4840/forgeguard/ --level <level> --value 4.6`, where <level> is $ARGUMENTS (naive, insider or stealthy; default insider).
3. Show the new lines of `results/cases.jsonl` (decision, route, gate reasons) and run
   `docker compose exec forgeguard forgeguard verify-audit`.
4. `docker compose down` when done.
