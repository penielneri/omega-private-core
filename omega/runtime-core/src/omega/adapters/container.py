from __future__ import annotations

from typing import Any, Sequence

from .agent_reach import AgentReachCapabilityAdapter
from .federation import OmegaFederatedComponentAdapter, build_default_federation_specs
from .agents import OmegaAgentExecutionLayer
from .cron import CronLearningWrapper, CronRegistrySyncAdapter
from .evaluation import GBrainEvalsAdapter, LocalEvaluationAdapter
from .memory import GBrainMemoryAdapter, LocalMemoryAdapter
from .model import DeterministicModelGateway, HermesModelGatewayAdapter
from .notification import LocalNotificationAdapter, TelegramNotificationAdapter
from .observability import LocalObservabilityAdapter
from .optimization import NoopOptimizationAdapter
from .plugin_bridge import HermesOmegaPluginBridge
from .tool import DeterministicToolAdapter
from .workflow import LocalWorkflowAdapter


class OmegaAdapterContainer:
    def __init__(
        self,
        runtime,
        *,
        agent_reach_command: Sequence[str] | None = None,
        agent_reach_root: str | None = None,
        agent_reach_source_version: str = "NOT_PINNED",
        agent_reach_source_commit: str = "NOT_PINNED",
    ):
        self.runtime = runtime
        self.memory_local = LocalMemoryAdapter(runtime)
        self.memory_gbrain = GBrainMemoryAdapter(runtime)
        self.model_deterministic = DeterministicModelGateway(runtime)
        self.model_hermes = HermesModelGatewayAdapter(runtime)
        self.tool_echo = DeterministicToolAdapter(runtime, name="echo")
        self.observability = LocalObservabilityAdapter(runtime)
        self.evaluation_local = LocalEvaluationAdapter(runtime)
        self.evaluation_gbrain = GBrainEvalsAdapter(runtime)
        self.optimization = NoopOptimizationAdapter()
        self.workflow = LocalWorkflowAdapter(runtime)
        self.notifications = LocalNotificationAdapter(runtime)
        self.telegram = TelegramNotificationAdapter(runtime)
        self.cron_sync = CronRegistrySyncAdapter(runtime)
        self.cron_learning = CronLearningWrapper(runtime)
        self.agent_reach = AgentReachCapabilityAdapter(
            runtime,
            command=agent_reach_command,
            source_root=agent_reach_root,
            source_version=agent_reach_source_version,
            source_commit=agent_reach_source_commit,
        )
        self.plugin_bridge = HermesOmegaPluginBridge(runtime)
        self.federation_specs = build_default_federation_specs()
        self.federation_adapters = {
            spec.component_id: OmegaFederatedComponentAdapter(runtime, spec)
            for spec in self.federation_specs
        }
        self.agent = OmegaAgentExecutionLayer(
            runtime,
            memory=self.memory_local,
            model=self.model_deterministic,
            tool=self.tool_echo,
            observability=self.observability,
        )
        adapters = (
            self.memory_local,
            self.memory_gbrain,
            self.model_deterministic,
            self.model_hermes,
            self.tool_echo,
            self.observability,
            self.evaluation_local,
            self.evaluation_gbrain,
            self.optimization,
            self.workflow,
            self.notifications,
            self.telegram,
            self.cron_sync,
            self.cron_learning,
            self.agent_reach,
            self.plugin_bridge,
        )
        self.adapters: dict[str, Any] = {adapter.adapter_id: adapter for adapter in adapters}
        self.adapters.update(
            {adapter.adapter_id: adapter for adapter in self.federation_adapters.values()}
        )

    def initialize_local(self):
        results = {}
        keys = (
            "memory.local",
            "model.deterministic",
            "tool.echo",
            "observability.local",
            "evaluation.local",
            "workflow.local",
            "notification.local-outbox",
            "cron.learning-wrapper",
            "capability.agent-reach",
            "live.hermes-omega-plugin-bridge",
        )
        for key in keys:
            results[key] = self.adapters[key].initialize()
        results["federation"] = {
            component_id: adapter.initialize()
            for component_id, adapter in self.federation_adapters.items()
        }
        return results

    def health(self):
        return {key: adapter.health() for key, adapter in self.adapters.items()}

    def capabilities(self):
        return {key: adapter.capabilities() for key, adapter in self.adapters.items()}
