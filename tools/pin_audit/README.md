# The pin audit

```
python3 tools/pin_audit/pin_audit.py tools/pin_audit/BenchRF.py -v
```

Exit 1 on any failure. It needs Python 3 and `hardware/checks/netlist.net`, nothing else.

- `pin_audit.py`: the engine, an unchanged copy from [ai-pcb-design](https://github.com/gallicchio/ai-pcb-design)
  (`tools/pin_audit/`), 2026-12-23.
- `BenchRF.py`: this board's table: rails, every supply, ground and strap pin with its data sheet line, and the signal lines
  from chip to chip. A new part, or a new pin on a supply, needs a row here.

What was found, and what this does not cover: [`docs/PIN_AUDIT.md`](../../docs/PIN_AUDIT.md).
