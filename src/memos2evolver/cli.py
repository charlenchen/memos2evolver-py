"""
MemOS ↔ Evolver Bridge CLI
==========================
Command-line interface for the bridge
"""

from __future__ import annotations

import argparse
import sys
from typing import Optional

from .bridge import BridgeConfig, MemOS2EvolverBridge
from .capsule import EvolutionEvent, MemOSTaskTemplate
from .schema import extract_keywords, derive_signals, simulate_memos_search


def create_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="MemOS ↔ Evolver Bridge CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    
    subparsers = parser.add_subparsers(dest="command", help="Available commands")
    
    # write-signal command
    write_parser = subparsers.add_parser(
        "write-signal",
        help="Write a signal to Evolver",
    )
    write_parser.add_argument(
        "--query", "-q",
        help="Search query text",
    )
    write_parser.add_argument(
        "--text", "-t",
        help="Text content (will auto-simulate search)",
    )
    write_parser.add_argument(
        "--simulate",
        action="store_true",
        help="Force simulate MemOS search (default if --real not specified)",
    )
    write_parser.add_argument(
        "--real",
        action="store_true",
        help="Use real MemOS search API (requires MemOS database)",
    )
    write_parser.add_argument(
        "--no-copy",
        action="store_true",
        help="Skip copying to Evolver inbox",
    )
    write_parser.add_argument(
        "--time-window", "-w",
        type=int,
        default=6,
        help="Time window in hours to limit search scope (B mechanism, default: 6)",
    )
    write_parser.add_argument(
        "--no-dedup",
        action="store_true",
        help="Disable A: Results Hash deduplication check",
    )
    write_parser.add_argument(
        "--enable-fingerprint", "-f",
        action="store_true",
        help="Enable C: content fingerprint check (Jaccard similarity)",
    )
    
    # read-capsules command
    read_parser = subparsers.add_parser(
        "read-capsules",
        help="Read new EvolutionEvents from Evolver",
    )
    read_parser.add_argument(
        "--since",
        help="Only read events after this ISO timestamp",
    )
    
    # sync command
    sync_parser = subparsers.add_parser(
        "sync",
        help="One-time sync: read capsules and create tasks",
    )
    
    # watch command
    watch_parser = subparsers.add_parser(
        "watch",
        help="Watch for file changes (continuous mode)",
    )
    
    # status command
    status_parser = subparsers.add_parser(
        "status",
        help="Show bridge status",
    )
    
    # config command
    config_parser = subparsers.add_parser(
        "config",
        help="Show current configuration",
    )
    
    return parser


def cmd_write_signal(bridge: MemOS2EvolverBridge, args: argparse.Namespace) -> int:
    """Handle write-signal command"""
    text = args.text or args.query
    
    if not text:
        print("[CLI] Error: --query or --text is required", file=sys.stderr)
        return 1
    
    # Extract keywords
    keywords = extract_keywords(text)
    
    print(f"[CLI] Writing signal for query: {text}")
    print(f"[CLI] Keywords: {', '.join(keywords) or '(none)'}")
    
    # Derive signals
    signals = derive_signals(keywords)
    print(f"[CLI] Derived signals: {', '.join(signals) or '(none)'}")
    
    # Use real MemOS search or simulation
    if args.real:
        print(f"[CLI] Using real MemOS search...")
        print(f"[CLI] Time window: {args.time_window}h (B: search scope)")

        # Build kwargs for write_signal_from_memos
        # A: Results Hash - disabled by --no-dedup
        # B: Time window - always enabled (for search scope)
        # C: Content fingerprint - enabled by --enable-fingerprint
        enable_a_dedup = not args.no_dedup
        enable_c_fingerprint = args.enable_fingerprint

        print(f"[CLI] Deduplication A (Results Hash): {'enabled' if enable_a_dedup else 'DISABLED'}")
        print(f"[CLI] Deduplication C (Fingerprint): {'enabled' if enable_c_fingerprint else 'disabled'}")

        kwargs = {
            "max_results": 10,
            "role": "assistant",
            "time_window_hours": args.time_window,  # B always enabled
            "enable_a_dedup": enable_a_dedup,
            "enable_content_fingerprint": enable_c_fingerprint,
        }

        filepath = bridge.write_signal_from_memos(text, **kwargs)
        if filepath:
            print(f"[CLI] Signal written to: {filepath}")
        else:
            print(f"[CLI] Signal SKIPPED (duplicate detected)")
    elif args.simulate or args.text:
        hits, _ = simulate_memos_search(text)
        print(f"[CLI] Simulated {len(hits)} MemOS hit(s)")
        if args.no_copy:
            filepath = bridge.write_signal(text, hits, keywords)
            print(f"[CLI] Signal written to: {filepath}")
        else:
            filepath = bridge.write_signal_for_evolver(text, hits, keywords)
            print(f"[CLI] Signal written to: {filepath}")
    else:
        hits = None
        if args.no_copy:
            filepath = bridge.write_signal(text, hits, keywords)
            print(f"[CLI] Signal written to: {filepath}")
        else:
            filepath = bridge.write_signal_for_evolver(text, hits, keywords)
            print(f"[CLI] Signal written to: {filepath}")
    
    return 0


def cmd_read_capsules(bridge: MemOS2EvolverBridge, args: argparse.Namespace) -> int:
    """Handle read-capsules command"""
    print("[CLI] Reading new EvolutionEvents from Evolver...")
    
    # Use read_evolver_capsules() for proper incremental filtering
    # (reads last_sync timestamp and only returns new events)
    events = bridge.read_evolver_capsules()
    
    if not events:
        print("[CLI] No new events found.")
        return 0
    
    print(f"[CLI] Found {len(events)} new event(s):\n")
    
    for event in events:
        print(f"Event: {event.id}")
        print(f"  Kind: {event.kind.value}")
        print(f"  Timestamp: {event.ts}")
        print(f"  Signals: {', '.join(event.get_signals()) if event.get_signals() else '(none)'}")
        print(f"  Mutation: {event.get_mutation_category() or '(none)'}")
        print(f"  Outcome: {event.outcome.status.value if event.outcome else '(none)'}")
        print(f"  Score: {event.outcome.score if event.outcome else 'N/A'}")
        print()
    
    # Convert to tasks
    tasks = bridge.to_mem_os_tasks(events)
    print(f"[CLI] Would create {len(tasks)} MemOS Task(s):\n")
    
    for task in tasks:
        print(f"Task: {task.task_id}")
        print(f"  Summary: {task.summary}")
        print(f"  Tags: {', '.join(task.tags)}")
        print()
    
    return 0


def cmd_sync(bridge: MemOS2EvolverBridge, _args: argparse.Namespace) -> int:
    """Handle sync command"""
    print("[CLI] Starting one-time sync...")
    
    result = bridge.sync_once()
    
    print(f"[CLI] Events read: {result['events_read']}")
    print(f"[CLI] Tasks created: {result['tasks_created']}")
    print(f"[CLI] Last sync: {result['last_sync'] or 'N/A'}")
    
    return 0


def cmd_watch(bridge: MemOS2EvolverBridge, _args: argparse.Namespace) -> int:
    """Handle watch command"""
    print("[CLI] Starting file watcher (Ctrl+C to stop)...")
    print("[CLI] Watching memory_graph.jsonl for changes")
    
    from watchdog.observers import Observer
    from watchdog.events import FileSystemEventHandler
    
    class GraphHandler(FileSystemEventHandler):
        def __init__(self, bridge: MemOS2EvolverBridge):
            self.bridge = bridge
            self.last_size = 0
        
        def on_modified(self, event):
            if event.is_directory:
                return
            
            if event.src_path.endswith("memory_graph.jsonl"):
                print(f"\n[CLI] Detected change in {event.src_path}")
                
                # Read new events
                events = self.bridge.read_evolver_capsules()
                
                if events:
                    print(f"[CLI] Found {len(events)} new event(s)")
                    
                    for event in events:
                        print(f"  - {event.get_summary()}")
                    
                    tasks = self.bridge.to_mem_os_tasks(events)
                    print(f"[CLI] Created {len(tasks)} task(s)")
    
    evolution_dir = bridge.config["evolver"]["evolution_dir"]
    
    handler = GraphHandler(bridge)
    observer = Observer()
    observer.schedule(handler, evolution_dir, recursive=False)
    observer.start()
    
    print(f"[CLI] Observer started for {evolution_dir}")
    
    try:
        import time
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n[CLI] Stopping watcher...")
        observer.stop()
    
    observer.join()
    
    return 0


def cmd_status(bridge: MemOS2EvolverBridge, _args: argparse.Namespace) -> int:
    """Handle status command"""
    import json
    
    status = bridge.get_status()
    print(json.dumps(status, indent=2))
    
    return 0


def cmd_config(bridge: MemOS2EvolverBridge, _args: argparse.Namespace) -> int:
    """Handle config command"""
    import json
    
    print(json.dumps(bridge.config, indent=2, default=str))
    
    return 0


def main() -> int:
    """Main entry point"""
    parser = create_parser()
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return 0
    
    # Load config and create bridge
    config_path = None  # Could add --config flag
    bridge = MemOS2EvolverBridge(config_path)
    
    # Route to command handler
    handlers = {
        "write-signal": cmd_write_signal,
        "read-capsules": cmd_read_capsules,
        "sync": cmd_sync,
        "watch": cmd_watch,
        "status": cmd_status,
        "config": cmd_config,
    }
    
    handler = handlers.get(args.command)
    if handler:
        return handler(bridge, args)
    
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
