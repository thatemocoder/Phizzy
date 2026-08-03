// The phone runs this app on a different device than the one running the
// backend, so "localhost" would point at the phone itself, not your
// machine. Find your machine's LAN IP with `ipconfig` (Windows - look for
// "IPv4 Address" under your wifi adapter) or `ifconfig`/`ip addr`
// (Mac/Linux - look for the address on your wifi interface), then set it
// below. Both devices must be on the same wifi network.
export const BASE_URL = 'http://192.168.1.100:8000';
