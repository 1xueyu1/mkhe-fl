from pytorchexample.strategy_mkhe import MKHEStrategy


class MKHEGradientAccumulationStrategy(MKHEStrategy):
    """MKHE gradient-accumulation secure aggregation strategy."""

    AGGREGATION_METHOD = "gradient_accumulation"
    AGGREGATE_ENDPOINT = "/aggregate/gradient"
    AGGREGATION_METHOD_ID = 1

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
            "accum_steps": int(self.agg_accum_steps),
        }

    def _strategy_metric_id(self) -> int:
        return self.AGGREGATION_METHOD_ID
