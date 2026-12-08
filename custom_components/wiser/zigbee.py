"""Helpers for publishing the Wiser Zigbee network."""

from __future__ import annotations

from typing import Any


def build_zigbee_network_data(wiserhub: Any) -> dict[str, list[dict[str, Any]]]:
    """Build a physical Zigbee graph from the hub's logical devices."""
    nodes = [{"id": 0, "label": "Wiser Hub", "group": "Controller"}]
    edges = []
    seen_node_ids = {0}

    for device in wiserhub.devices.all:
        # Cloud equipment has no radio node; never alias it to the hub (0).
        if (device.product_type == "EVSE"
                and not getattr(device, "has_physical_device", True)
                and device.equipment.cloud_managed):
            equipment_id = device.equipment_id
            node_id = -1_000_000_000_000 - equipment_id
            if node_id not in seen_node_ids:
                seen_node_ids.add(node_id)
                nodes.append({
                    "id": node_id,
                    "label": device.name,
                    "group": "EVSE",
                    "device_id": device.id,
                    "equipment_id": equipment_id,
                    "connection_type": "cloud",
                })
            # The frontend adds the logical cloud path, not a Zigbee edge.
            continue
        node_id = device.node_id
        if node_id in seen_node_ids:
            continue
        seen_node_ids.add(node_id)

        room = wiserhub.rooms.get_by_device_id(device.id)
        nodes.append(
            {
                "id": node_id,
                "label": f"{device.name}\n({room.name if room else 'No Room'})",
                "group": device.product_type,
            }
        )

        if device.product_type in ["SmartPlug", "HeatingActuator"]:
            lqi = device.signal.displayed_signal_strength
        else:
            lqi = (
                f"{device.signal.displayed_signal_strength} "
                f"({device.signal.controller_signal_strength}%)"
            )

        edge = {
            "id": f"{node_id}-{device.parent_node_id}",
            "from": node_id,
            "to": device.parent_node_id,
            "label": lqi,
        }
        if lqi == "NoSignal":
            edge["color"] = "#db4437"

        edges.append(edge)

    return {"nodes": nodes, "edges": edges}
