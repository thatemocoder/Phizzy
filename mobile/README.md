# Phizzy.AI
Introducing Phizzy, your personal phsiotherapy buddy, here to stick with you every step of the way. 

## Connecting to the backend

`src/api/client.js` talks to the FastAPI backend in `backend/` (see `backend/api/README.md` for
the endpoints themselves). The base URL lives in `src/api/config.js`:

```js
export const BASE_URL = 'http://192.168.1.100:8000';
```

**This must be your development machine's LAN IP, not `localhost`.** The app runs on your phone
(a physical device or emulator), which is a different device on the network than the machine
running `uvicorn` - `localhost` on the phone means the phone itself, so it can never reach a
server running on your laptop.

To find your machine's LAN IP:

- **Windows:** run `ipconfig` and look for the "IPv4 Address" under your active wifi adapter.
- **Mac/Linux:** run `ifconfig` (or `ip addr`) and look for the address on your wifi interface
  (usually `en0` on Mac, `wlan0` on Linux).

Then edit `BASE_URL` in `src/api/config.js` to `http://<that IP>:8000`. Both the phone and your
development machine need to be on the same wifi network, and the backend needs to be running with
`uvicorn api.main:app --host 0.0.0.0 --port 8000` (see `backend/api/README.md` for why
`--host 0.0.0.0` matters here).
