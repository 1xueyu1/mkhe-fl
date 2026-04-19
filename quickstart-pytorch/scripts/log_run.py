import argparse
import csv
import pathlib
from datetime import datetime


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Append one Flower/MKHE experiment record into CSV."
    )
    parser.add_argument("dataset", help="Dataset name (e.g., mnist, fashionmnist, cifar10)")
    parser.add_argument("mode", choices=["mkhe", "plaintext"], help="Encryption mode")
    parser.add_argument(
        "strategy",
        choices=["weighted_average", "gradient_accumulation", "momentum"],
        help="Aggregation strategy name",
    )
    parser.add_argument("clients", type=int, help="Number of participating clients")
    parser.add_argument("num_rounds", type=int, help="Number of server rounds")
    parser.add_argument("local_epochs", type=int, help="Local epochs per round")
    parser.add_argument("lr", type=float, help="Learning rate")
    parser.add_argument("--round", type=int, default=0, help="Final round index")
    parser.add_argument("--accuracy", type=float, default=None, help="Final accuracy")
    parser.add_argument("--loss", type=float, default=None, help="Final loss")
    parser.add_argument("--avg-train-loss", type=float, default=None, help="Average train loss")
    parser.add_argument("--client-train-ms", type=float, default=None)
    parser.add_argument("--client-encrypt-ms", type=float, default=None)
    parser.add_argument("--client-payload-bytes", type=float, default=None)
    parser.add_argument("--aggregate-ms", type=float, default=None)
    parser.add_argument("--decrypt-ms", type=float, default=None)
    parser.add_argument("--server-update-ms", type=float, default=None)
    parser.add_argument("--encrypted-compute-ms", type=float, default=None)
    parser.add_argument("--mkhe-round-ms", type=float, default=None)
    parser.add_argument("--input-cipher-count", type=float, default=None)
    parser.add_argument("--output-cipher-count", type=float, default=None)
    parser.add_argument("--estimated-cipher-ref-bytes", type=float, default=None)
    parser.add_argument("--weight-count", type=float, default=None)
    parser.add_argument(
        "--output",
        type=pathlib.Path,
        default=pathlib.Path("outputs/experiment_log.csv"),
        help="CSV file to append to",
    )
    return parser.parse_args()


def _pick(value: object) -> object:
    return "" if value is None else value


def append_row(args: argparse.Namespace) -> None:
    args.output.parent.mkdir(parents=True, exist_ok=True)
    row = {
        "timestamp": datetime.utcnow().isoformat(),
        "dataset": args.dataset,
        "mode": args.mode,
        "strategy": args.strategy,
        "clients": int(args.clients),
        "num_rounds": int(args.num_rounds),
        "local_epochs": int(args.local_epochs),
        "lr": float(args.lr),
        "round": int(args.round),
        "accuracy": _pick(args.accuracy),
        "loss": _pick(args.loss),
        "avg_train_loss": _pick(args.avg_train_loss),
        "client_train_ms": _pick(args.client_train_ms),
        "client_encrypt_ms": _pick(args.client_encrypt_ms),
        "client_payload_bytes": _pick(args.client_payload_bytes),
        "aggregate_ms": _pick(args.aggregate_ms),
        "decrypt_ms": _pick(args.decrypt_ms),
        "server_update_ms": _pick(args.server_update_ms),
        "encrypted_compute_ms": _pick(args.encrypted_compute_ms),
        "mkhe_round_ms": _pick(args.mkhe_round_ms),
        "input_cipher_count": _pick(args.input_cipher_count),
        "output_cipher_count": _pick(args.output_cipher_count),
        "estimated_cipher_ref_bytes": _pick(args.estimated_cipher_ref_bytes),
        "weight_count": _pick(args.weight_count),
    }
    write_header = not args.output.exists()
    with args.output.open("a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=row.keys())
        if write_header:
            writer.writeheader()
        writer.writerow(row)
    print(f"logged: {row}")


def main() -> None:
    args = parse_args()
    append_row(args)


if __name__ == "__main__":
    main()
