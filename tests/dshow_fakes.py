"""A fake DirectShow control interface shared by the camera-control tests."""


class FakeIface:
    """Same shape as the comtypes interfaces: GetRange/Get return tuples."""

    def __init__(self, ranges, values=None, refuse=()):
        self.ranges = ranges  # prop -> (min, max, step, default, caps)
        self.values = dict(values or {})  # prop -> (value, flags)
        self.refuse = set(refuse)
        self.sets = []

    def GetRange(self, prop):
        if prop not in self.ranges:
            raise OSError("unsupported")
        return self.ranges[prop]

    def Get(self, prop):
        if prop not in self.values:
            raise OSError("no value")
        return self.values[prop]

    def Set(self, prop, value, flags):
        if prop in self.refuse:
            raise OSError("refused")
        self.sets.append((prop, value, flags))
        self.values[prop] = (value, flags)
