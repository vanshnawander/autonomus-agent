"""Keep tests away from the settings and prompts of a real installation."""
import os
import tempfile

os.environ["DEVIN_ORCH_CONFIG_DIR"] = tempfile.mkdtemp(prefix="orchestrator-test-config-")
for _name in ("DEVIN_ORCH_LLM_MAX_TOKENS", "DEVIN_ORCH_LLM_MODEL"):
    os.environ.setdefault(_name, {"DEVIN_ORCH_LLM_MAX_TOKENS": "4000", "DEVIN_ORCH_LLM_MODEL": "z-ai/glm-5.3-flash"}[_name])
