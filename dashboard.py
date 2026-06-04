"""
Live Dashboard — Part E (Bonus 10 points)
Shows real-time store metrics updating as events flow in.
Run: python dashboard.py --store STORE_BLR_002
"""
import httpx
import time
import argparse
from rich.live import Live
from rich.table import Table
from rich.panel import Panel
from rich.columns import Columns
from rich.text import Text
from rich import box
from datetime import datetime


def fetch_metrics(api_url: str, store_id: str):
    try:
        m = httpx.get(f"{api_url}/stores/{store_id}/metrics", timeout=5).json()
        f = httpx.get(f"{api_url}/stores/{store_id}/funnel", timeout=5).json()
        a = httpx.get(f"{api_url}/stores/{store_id}/anomalies", timeout=5).json()
        h = httpx.get(f"{api_url}/stores/{store_id}/heatmap", timeout=5).json()
        return m, f, a, h
    except Exception as e:
        return None, None, None, None


def make_dashboard(store_id: str, metrics, funnel, anomalies, heatmap):
    now = datetime.now().strftime("%H:%M:%S")

    # Header
    header = Panel(
        f"[bold cyan]Store Intelligence Dashboard[/bold cyan]  "
        f"[dim]Store: {store_id}  |  Updated: {now}[/dim]",
        box=box.DOUBLE
    )

    if metrics is None:
        return Panel("[red]API not reachable — is the server running?[/red]")

    # Metrics table
    metrics_table = Table(title="Live Metrics", box=box.ROUNDED, style="cyan")
    metrics_table.add_column("Metric", style="bold")
    metrics_table.add_column("Value", justify="right")

    metrics_table.add_row("Unique Visitors", str(metrics.get("unique_visitors", 0)))
    metrics_table.add_row(
        "Conversion Rate",
        f"{round(metrics.get('conversion_rate', 0) * 100, 1)}%"
    )
    metrics_table.add_row(
        "Avg Dwell Time",
        f"{round(metrics.get('avg_dwell_ms', 0) / 1000, 1)}s"
    )
    metrics_table.add_row("Queue Depth", str(metrics.get("queue_depth", 0)))
    metrics_table.add_row(
        "Abandonment Rate",
        f"{round(metrics.get('abandonment_rate', 0) * 100, 1)}%"
    )

    # Funnel table
    funnel_table = Table(title="Conversion Funnel", box=box.ROUNDED, style="green")
    funnel_table.add_column("Stage", style="bold")
    funnel_table.add_column("Count", justify="right")
    funnel_table.add_column("Drop-off", justify="right")

    if funnel:
        for stage in funnel.get("funnel", []):
            dropoff = stage.get("dropoff_pct", 0)
            color = "red" if dropoff > 50 else "yellow" if dropoff > 20 else "green"
            funnel_table.add_row(
                stage["stage"],
                str(stage["count"]),
                f"[{color}]{dropoff}%[/{color}]"
            )

    # Anomalies table
    anomaly_table = Table(title="Active Anomalies", box=box.ROUNDED, style="yellow")
    anomaly_table.add_column("Type", style="bold")
    anomaly_table.add_column("Severity")
    anomaly_table.add_column("Action")

    anomaly_list = anomalies.get("anomalies", []) if anomalies else []
    if anomaly_list:
        for a in anomaly_list:
            sev = a.get("severity", "INFO")
            color = "red" if sev == "CRITICAL" else "yellow" if sev == "WARN" else "blue"
            anomaly_table.add_row(
                a.get("type", ""),
                f"[{color}]{sev}[/{color}]",
                a.get("suggested_action", "")[:40]
            )
    else:
        anomaly_table.add_row("[green]No anomalies[/green]", "", "")

    # Heatmap table
    heatmap_table = Table(title="Zone Heatmap", box=box.ROUNDED, style="magenta")
    heatmap_table.add_column("Zone", style="bold")
    heatmap_table.add_column("Visits", justify="right")
    heatmap_table.add_column("Avg Dwell", justify="right")
    heatmap_table.add_column("Score", justify="right")

    heatmap_list = heatmap.get("heatmap", []) if heatmap else []
    for zone in sorted(heatmap_list, key=lambda x: x.get("normalized_score", 0), reverse=True):
        score = zone.get("normalized_score", 0)
        bar = "█" * int(score / 10) + "░" * (10 - int(score / 10))
        heatmap_table.add_row(
            zone.get("zone_id", ""),
            str(zone.get("visit_count", 0)),
            f"{round(zone.get('avg_dwell_ms', 0)/1000, 1)}s",
            f"{bar} {score}"
        )

    from rich.layout import Layout
    layout = Layout()
    layout.split_column(
        Layout(header, size=3),
        Layout(name="middle"),
        Layout(name="bottom")
    )
    layout["middle"].split_row(
        Layout(metrics_table),
        Layout(funnel_table)
    )
    layout["bottom"].split_row(
        Layout(anomaly_table),
        Layout(heatmap_table)
    )
    return layout


def run_dashboard(store_id: str, api_url: str, refresh_seconds: int = 3):
    print(f"Starting dashboard for {store_id}... Press Ctrl+C to stop.")
    with Live(refresh_per_second=1, screen=True) as live:
        while True:
            metrics, funnel, anomalies, heatmap = fetch_metrics(api_url, store_id)
            dashboard = make_dashboard(store_id, metrics, funnel, anomalies, heatmap)
            live.update(dashboard)
            time.sleep(refresh_seconds)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--store", default="STORE_BLR_002")
    parser.add_argument("--api", default="http://localhost:8000")
    parser.add_argument("--refresh", type=int, default=3)
    args = parser.parse_args()
    run_dashboard(args.store, args.api, args.refresh)