import { useEffect, useState } from "react";

import {
  ReactFlow,
  Background,
  Controls,
  MiniMap,
  Handle,
  Position,
  useNodesState
} from "@xyflow/react";

import dagre from "@dagrejs/dagre";

import { useDashboard } from "../context/DashboardContext";

import DeviceIcon, { deviceRole } from "./DeviceIcon";
import Details from "./Details";


const WIDTH = 140;
const HEIGHT = 105;

const ranks = {
  controller: 0,
  gateway: 0,
  server: 0,
  core: 1,
  distribution: 2,
  access: 3,
  switch: 3,
  ap: 4,
  host: 5
};

const roleNames = {
  controller: "SDN Controller",
  gateway: "Gateway",
  server: "Server",
  core: "Core Switch",
  distribution: "Distribution Switch",
  access: "Access Switch",
  switch: "Switch",
  host: "Computer",
  ap: "Wireless AP"
};


function NetworkDevice({ data, selected }) {

  const role = deviceRole(data);

  return (

    <div
      className={`network-device ${selected ? "selected" : ""}`}
      data-status={data.status || "unknown"}
    >

      <Handle
        type="target"
        position={Position.Top}
        isConnectable={false}
      />

      <span className="device-status" />

      <DeviceIcon role={role} size={44} />

      <strong className="text-truncate w-100">

        {data.label ||
          data.display_name ||
          data.name ||
          data.id}

      </strong>

      <small className="text-secondary">
        {roleNames[role] || role}
      </small>

      <small className="device-address">

        {data.ip || (
          data.vlan != null
            ? `VLAN ${data.vlan}`
            : " "
        )}

      </small>

      <Handle
        type="source"
        position={Position.Bottom}
        isConnectable={false}
      />

    </div>
  );
}

const nodeTypes = {
  device: NetworkDevice
};


function makeNode(device, position) {

  return {
    id: String(device.id),
    type: "device",
    position,
    data: device,
    draggable: true
  };
}


function makeEdges(topology) {

  const devices = new Map(

    topology.nodes.map(node => [
      String(node.id),
      node
    ])

  );

  return topology.links

    .filter(link =>
      devices.has(String(link.source)) &&
      devices.has(String(link.target))
    )

    .map(link => {

      let source = String(link.source);
      let target = String(link.target);

      const sourceRole = deviceRole(devices.get(source));
      const targetRole = deviceRole(devices.get(target));

      if (
        (ranks[sourceRole] ?? 6) >
        (ranks[targetRole] ?? 6)
      ) {
        [source, target] = [target, source];
      }

      const color =

        link.status === "up"
          ? "var(--status-up)"
          : link.status === "down"
            ? "var(--status-down)"
            : "var(--status-unknown)";

      const label =

        link.vlan != null
          ? `VLAN ${link.vlan}`
          : link.trunks?.length
            ? "Trunk"
            : "";

      return {

        id: String(link.id),

        source,
        target,

        type: "smoothstep",

        label,

        animated:
          link.status === "up" &&
          Number(link.rate_bps) > 0,

        style: {
          stroke: color,
          strokeWidth: 1.6
        },

        labelStyle: {
          fill: "var(--text-color)",
          fontSize: 10
        },

        labelBgStyle: {
          fill: "var(--panel-bg)"
        }

      };
    });
}


function arrange(topology) {

  const graph = new dagre.graphlib.Graph();

  graph.setDefaultEdgeLabel(() => ({}));

  graph.setGraph({

    rankdir: "TB",

    nodesep: 22,

    ranksep: 90,

    marginx: 30,
    marginy: 30

  });

  topology.nodes.forEach(device => {

    graph.setNode(String(device.id), {
      width: WIDTH,
      height: HEIGHT
    });

  });

  makeEdges(topology).forEach(edge => {
    graph.setEdge(edge.source, edge.target);
  });

  dagre.layout(graph);

  return topology.nodes.map(device => {

    const position = graph.node(String(device.id));

    return makeNode(device, {

      x: position.x - WIDTH / 2,
      y: position.y - HEIGHT / 2

    });

  });
}


function NetworkGraph({ topology }) {

  const { theme, online } = useDashboard();

  const [initialNodes] = useState(() => arrange(topology));

  const [nodes, setNodes, onNodesChange] =
    useNodesState(initialNodes);

  const [instance, setInstance] = useState(null);

  const [selected, setSelected] = useState(null);

  const edges = makeEdges(topology);


  // Update live data while preserving manually dragged positions.

  useEffect(() => {

    setNodes(previous => {

      const existing = new Map(
        previous.map(node => [node.id, node])
      );

      const occupied = previous.map(node => node.position);

      const hasNew = topology.nodes.some(device =>
        !existing.has(String(device.id))
      );

      const layout = hasNew
        ? new Map(
            arrange(topology).map(node => [node.id, node])
          )
        : new Map();

      return topology.nodes.map(device => {

        const id = String(device.id);

        const old = existing.get(id);

        if (old) {

          return {

            ...old,

            data: device

          };
        }

        const position = {
          ...layout.get(id).position
        };

        while (

          occupied.some(point =>
            Math.abs(position.x - point.x) < WIDTH + 10 &&
            Math.abs(position.y - point.y) < HEIGHT + 10
          )

        ) {
          position.x += WIDTH + 25;
        }

        occupied.push(position);

        return makeNode(device, position);

      });

    });

  }, [topology, setNodes]);


  function resetLayout() {

    setNodes(arrange(topology));

    requestAnimationFrame(() => {

      requestAnimationFrame(() => {

        instance?.fitView({
          padding: 0.15,
          duration: 300
        });

      });

    });
  }


  function focusDevice(id) {

    if (!id) return;

    setSelected({
      type: "node",
      id
    });

    instance?.fitView({

      nodes: [{ id }],

      padding: 0.6,

      maxZoom: 1.2,

      duration: 300

    });
  }


  const selectedData =

    selected?.type === "node"

      ? topology.nodes.find(
          node => String(node.id) === selected.id
        )

      : selected?.type === "link"

        ? topology.links.find(
            link => String(link.id) === selected.id
          )

        : null;


  return (

    <>

      <section className="panel">

        <div className="panel-heading flex-wrap gap-2">

          <div>

            <strong>Live Network Map</strong>

            <div className="small text-secondary">

              {topology.nodes.length} devices ·{" "}
              {topology.links.length} connections

            </div>

          </div>

          <div className="d-flex flex-wrap gap-2">

            <select

              className="form-select form-select-sm w-auto"

              value=""

              onChange={event =>
                focusDevice(event.target.value)
              }

              aria-label="Locate network device"

            >

              <option value="">Locate device</option>

              {topology.nodes.map(device => (

                <option key={device.id} value={device.id}>

                  {device.name || device.id}

                </option>

              ))}

            </select>


            <button

              className="btn btn-sm btn-outline-secondary"

              onClick={() =>
                instance?.fitView({
                  padding: 0.15,
                  duration: 300
                })
              }

            >

              <i className="bi bi-arrows-fullscreen me-1" />

              Fit

            </button>


            <button

              className="btn btn-sm btn-outline-secondary"

              onClick={resetLayout}

            >

              <i className="bi bi-arrow-clockwise me-1" />

              Arrange

            </button>

          </div>

        </div>


        {!online && (

          <div className="px-3 py-2 small text-secondary border-bottom">

            Showing last available topology snapshot.

          </div>

        )}


        <div className="topology-canvas">

          <ReactFlow

            nodes={nodes}
            edges={edges}
            nodeTypes={nodeTypes}
          

            colorMode={theme}

            onNodesChange={onNodesChange}

            onInit={setInstance}

            onNodeClick={(_, node) =>
              setSelected({
                type: "node",
                id: node.id
              })
            }

            onEdgeClick={(_, edge) =>
              setSelected({
                type: "link",
                id: edge.id
              })
            }

            onPaneClick={() => setSelected(null)}

            nodesDraggable

            nodesConnectable={false}

            edgesReconnectable={false}

            deleteKeyCode={null}

            fitView

            fitViewOptions={{ padding: 0.15 }}

            minZoom={0.05}

            maxZoom={3}

          >

            <Background

              color={
                theme === "dark"
                  ? "#363c40"
                  : "#d5dadd"
              }

              gap={22}

              size={1}

            />

            <Controls showInteractive={false} />

            <MiniMap

              pannable

              zoomable

              nodeColor={node =>
                node.data.status === "down"
                  ? "#b86b64"
                  : "#84998c"
              }

            />

          </ReactFlow>

        </div>


        <div className="topology-legend">

          <span className="status-up">

            <span className="status-dot" />

            Operational

          </span>

          <span className="status-down">

            <span className="status-dot" />

            Disconnected

          </span>

          <span className="status-unknown">

            <span className="status-dot" />

            Unknown

          </span>

          <span className="text-secondary">

            Moving dashed lines indicate measured traffic.

          </span>

        </div>

      </section>


      {selected && (

        <div className="mt-3">

          <Details

            title={
              selected.type === "node"
                ? "Device Inspector"
                : "Link Inspector"
            }

            data={selectedData}

            onClose={() => setSelected(null)}

          />

        </div>

      )}

    </>
  );
}


export default function Topology() {

  const { topology } = useDashboard();

  if (!topology?.nodes || !topology?.links) {

    return (

      <div className="panel empty-state">

        <i className="bi bi-diagram-3 fs-1" />

        <h6 className="mt-3">
          Waiting for network topology
        </h6>

        <p className="mb-0">
          Start the Mininet campus network.
        </p>

      </div>
    );
  }

  return <NetworkGraph topology={topology} />;
}