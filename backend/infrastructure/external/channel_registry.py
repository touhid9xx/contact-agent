"""Channel registry: Channel -> sender adapter (voice lands in B10)."""

from backend.application.ports import ChannelSenderPort
from backend.domain.value_objects import Channel


class DictChannelRegistry:
    def __init__(self, channels: dict[Channel, ChannelSenderPort]) -> None:
        self._channels = dict(channels)

    def get(self, channel: Channel) -> ChannelSenderPort:
        return self._channels[channel]
