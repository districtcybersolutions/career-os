# Tools

`claims.py` checks facts and preparation documents, and lets you, the owner,
approve and retire facts. Run it from the workspace folder:

```bash
python3 -B .career-os/tools/claims.py check   --workspace .
python3 .career-os/tools/claims.py approve --workspace . F-0001
python3 .career-os/tools/claims.py retire  --workspace . F-0001
```

Run `approve` and `retire` in your own terminal, never through an assistant.

`approve` moves the draft to `recovery/` instead of deleting it, and never
overwrites or deletes anything there. Exit 2 with `APPROVED, NEEDS YOUR
ATTENTION` means the fact was approved but the draft changed afterwards or
could not be moved: follow the message. Delete recovery copies yourself
when you no longer need them.

Exit codes of `check`: 0 passed, 1 findings. 2 is not a pass: no grounded
claim was checked, or something could not be checked. A pass is structural
only. It does not show that any statement is true.
