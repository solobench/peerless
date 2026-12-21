"""Read only provider registration flags and known switch booleans. Never load third-party runtime code."""
import json, tomllib
from .evidence import HOME
PACK=('input-router','model-router','effort-optimizer','cache-clock','research-router','handoff','efficient-browser-use','savings-proof','mods')
def inspect():
    out={}
    for p,path in [('codex','.codex/config.toml'),('claude','.claude/settings.json'),('antigravity','.gemini/config/mcp_config.json')]:
        f=HOME/path
        try:
            doc=tomllib.loads(f.read_text()) if p=='codex' else json.loads(f.read_text())
            entries=doc.get('plugins',{}) if p=='codex' else doc.get('enabledPlugins',{})
            registered=[]
            for name in PACK:
                value=entries.get(name+'@token-saving-mods')
                if value is True or isinstance(value,dict) and value.get('enabled'):registered.append(name)
            switches=HOME/path.split('/')[0]/'mods/switches.json'
            flags=json.loads(switches.read_text()) if switches.is_file() else {}
            known={k:v for k,v in flags.items() if k.split(':')[0] in PACK and isinstance(v,bool)}
            out[p]=dict(registered=registered,switches=known,context_mode='antigravity-context-mode' in doc.get('mcpServers',{}),
                worker={'codex':'ignore user config, disable plugins, hooks, multi-agent and tools',
                        'claude':'safe mode, strict empty MCP, no tools, explicit effort cap',
                        'antigravity':'ephemeral home and explicit command, MCP and file denial'}[p],
                bridge_helpers='no idle calls, no external plugin routing, one extraction per selected batch',
                host='registration does not prove execution, existing desktop hooks remain host-controlled')
        except (OSError,ValueError,AttributeError):out[p]=dict(host='registration inspection unavailable')
    return out
