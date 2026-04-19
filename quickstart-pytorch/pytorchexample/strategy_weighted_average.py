from pytorchexample.strategy_mkhe import MKHEStrategy


class MKHEWeightedAverageStrategy(MKHEStrategy):
    """MKHE weighted-average strategy (FedAvg-style secure aggregation)."""

    AGGREGATION_METHOD = "weighted_average"
    AGGREGATE_ENDPOINT = "/aggregate/weighted"
    AGGREGATION_METHOD_ID = 0

    def __init__(self, *args, **kwargs):
        kwargs["aggregation_method"] = self.AGGREGATION_METHOD
        super().__init__(*args, **kwargs)

    def _strategy_aggregate_payload(
        self,
        server_round,
        cipher_groups,
        client_count,
        current_cipher_ids,
    ):
        return {
            "round": int(server_round),
            "cipher_groups": cipher_groups,
            "client_count": int(client_count),
            "current_cipher_ids": current_cipher_ids,
            "average_domain": self.mkhe_average_domain,
            "prune_inputs": bool(self.mkhe_prune_inputs),
            "server_lr": float(self.agg_server_lr),
        }

    def _strategy_metric_id(self) -> int:
        return self.AGGREGATION_METHOD_ID
