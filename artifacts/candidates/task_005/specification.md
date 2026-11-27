# Feature: Command Schema Introspection via Command.to_dict()

## Motivation
Automated tooling, web UI generators, and IDE plugins need a JSON-serializable dictionary representation of a Click command hierarchy.

## Requirements
1. Add `to_dict(self) -> Dict[str, Any]` to `Command` (`src/click/core.py`).
   - Returns:
     ```python
     {
         "name": self.name,
         "help": self.help,
         "hidden": self.hidden,
         "params": [
             {
                 "name": p.name,
                 "param_type_name": p.param_type_name,
                 "opts": list(p.opts),
                 "required": p.required,
                 "type": getattr(p.type, "name", str(p.type)),
             }
             for p in self.params
         ],
     }
     ```
2. Override `to_dict(self) -> Dict[str, Any]` in `Group`:
   - Include all `Command.to_dict()` keys.
   - Add `"commands": {name: cmd.to_dict() for name, cmd in self.commands.items()}`.
