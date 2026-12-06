from ryu.base import app_manager
from ryu.controller import ofp_event
from ryu.controller.handler import CONFIG_DISPATCHER
from ryu.controller.handler import set_ev_cls
from ryu.ofproto import ofproto_v1_3
from ryu.lib.packet import ether_types


class CampusController(app_manager.RyuApp):

    OFP_VERSIONS = [ofproto_v1_3.OFP_VERSION]

    def add_flow(self, datapath, priority, match, actions):

        ofproto = datapath.ofproto
        parser = datapath.ofproto_parser

        instructions = [
            parser.OFPInstructionActions(
                ofproto.OFPIT_APPLY_ACTIONS,
                actions
            )
        ]

        mod = parser.OFPFlowMod(
            datapath=datapath,
            priority=priority,
            match=match,
            instructions=instructions
        )

        datapath.send_msg(mod)

    @set_ev_cls(
        ofp_event.EventOFPSwitchFeatures,
        CONFIG_DISPATCHER
    )
    def switch_features_handler(self, ev):

        datapath = ev.msg.datapath
        ofproto = datapath.ofproto
        parser = datapath.ofproto_parser

        normal = parser.OFPActionOutput(
            ofproto.OFPP_NORMAL
        )

        controller = parser.OFPActionOutput(
            ofproto.OFPP_CONTROLLER,
            ofproto.OFPCML_NO_BUFFER
        )

        # Forward regular traffic using OVS VLAN rules.
        self.add_flow(
            datapath,
            0,
            parser.OFPMatch(),
            [normal]
        )

        # Forward ARP normally and send a copy to Ryu.
        self.add_flow(
            datapath,
            10,
            parser.OFPMatch(
                eth_type=ether_types.ETH_TYPE_ARP
            ),
            [normal, controller]
        )

        # Send LLDP to Ryu for topology discovery.
        self.add_flow(
            datapath,
            20,
            parser.OFPMatch(
                eth_type=ether_types.ETH_TYPE_LLDP
            ),
            [controller]
        )

        self.logger.info(
            "Campus switch connected: DPID=%s",
            datapath.id
        )