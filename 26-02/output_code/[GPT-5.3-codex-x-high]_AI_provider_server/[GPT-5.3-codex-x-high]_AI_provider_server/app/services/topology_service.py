from __future__ import annotations

from collections import defaultdict

from app.domain.models import (
    ProviderRegistry,
    TopologyValidationIssue,
    TopologyValidationReport,
)


class TopologyService:
    """Validates provider topology graph and collision-prone settings."""

    def validate(self, registry: ProviderRegistry) -> TopologyValidationReport:
        issues: list[TopologyValidationIssue] = []
        providers = [provider for provider in registry.providers if provider.enabled]

        id_set = {provider.id for provider in providers}

        zone_priority_map: dict[tuple[str, int], list[str]] = defaultdict(list)
        base_url_map: dict[str, list[str]] = defaultdict(list)

        for provider in providers:
            zone_priority_map[(provider.topology.zone, provider.topology.priority)].append(provider.id)
            base_url_map[provider.base_url].append(provider.id)

            for dep in provider.topology.dependencies:
                if dep not in id_set:
                    issues.append(
                        TopologyValidationIssue(
                            provider_id=provider.id,
                            message=f"Dependency '{dep}' does not exist in enabled providers",
                            severity="error",
                        )
                    )

        for (zone, priority), ids in zone_priority_map.items():
            if len(ids) > 1:
                joined_ids = ", ".join(sorted(ids))
                issues.append(
                    TopologyValidationIssue(
                        provider_id=joined_ids,
                        message=(
                            f"Providers share the same topology slot (zone={zone}, priority={priority}). "
                            "Requests may require explicit provider/model to avoid ambiguity."
                        ),
                        severity="warning",
                    )
                )

        for base_url, ids in base_url_map.items():
            if len(ids) > 1:
                joined_ids = ", ".join(sorted(ids))
                issues.append(
                    TopologyValidationIssue(
                        provider_id=joined_ids,
                        message=(
                            f"Multiple providers point to the same base_url '{base_url}'. "
                            "Ensure model namespaces do not collide."
                        ),
                        severity="warning",
                    )
                )

        issues.extend(self._detect_cycles(providers))

        has_error = any(issue.severity == "error" for issue in issues)
        return TopologyValidationReport(valid=not has_error, issues=issues)

    @staticmethod
    def ordered_provider_ids(registry: ProviderRegistry) -> list[str]:
        providers = [provider for provider in registry.providers if provider.enabled]
        providers.sort(
            key=lambda p: (
                p.topology.zone,
                p.topology.priority,
                -p.topology.weight,
                p.id,
            )
        )
        return [provider.id for provider in providers]

    def _detect_cycles(self, providers: list) -> list[TopologyValidationIssue]:
        edges = {provider.id: provider.topology.dependencies for provider in providers}
        visited: set[str] = set()
        stack: set[str] = set()
        cycle_issues: list[TopologyValidationIssue] = []

        def dfs(node: str, path: list[str]) -> None:
            if node in stack:
                cycle_path = " -> ".join(path + [node])
                cycle_issues.append(
                    TopologyValidationIssue(
                        provider_id=node,
                        message=f"Topology dependency cycle detected: {cycle_path}",
                        severity="error",
                    )
                )
                return
            if node in visited:
                return

            visited.add(node)
            stack.add(node)
            for dep in edges.get(node, []):
                if dep in edges:
                    dfs(dep, path + [node])
            stack.remove(node)

        for provider_id in edges:
            dfs(provider_id, [])

        return cycle_issues
