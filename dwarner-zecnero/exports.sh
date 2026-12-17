# PORTS
export APP_ZECNERO_P2P_PORT="8733"
export APP_ZECNERO_RPC_PORT="8732"

# RPC CREDENTIALS
export APP_ZECNERO_RPC_USER="umbrel"
export APP_ZECNERO_RPC_PASS="$(derive_entropy "app-${EXPORTS_APP_ID}-seed-rpc-pass")"
