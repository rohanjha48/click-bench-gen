# Feature: Command Schema Introspection (`Command.to_dict()`)

External CLI inspectors and doc generators lack a built-in dictionary export of a Click command tree.

## Requirements
1. Add `to_dict(self) -> Dict[str, Any]` to `Command` in `src/click/core.py`, returning:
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
2. Override `Group.to_dict(self) -> Dict[str, Any]` to include `"commands": {name: cmd.to_dict() for name, cmd in self.commands.items()}`.
