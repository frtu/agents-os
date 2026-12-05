# Evals — change-management-3-recon

Script-checkable cases run as unit tests:

```bash
python3 -m unittest discover -s <skills-dir>/change-management-3-recon/scripts -p 'test_*.py'
```

`scripts/test_recon.py` holds E1–E6 (one test per case, named `test_e{n}_*`).
Agent-behaviour cases (G) are scored after a real run. Registry: [`cases/README.md`](./cases/README.md).
