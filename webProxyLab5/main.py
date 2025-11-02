#!/usr/bin/env python3
"""
HTTP Caching Proxy Server
Usage: python3 main.py <proxy_ip>
Example: python3 main.py 127.0.0.1
"""

from socket import *
import sys
import os

# ================================
# 1. Parse command-line arguments
# ================================
if len(sys.argv) <= 1:
    print('Usage: python3 main.py <proxy_ip>')
    print('Example: python3 main.py 127.0.0.1')
    sys.exit(2)

proxy_ip   = sys.argv[1]        # e.g., "127.0.0.1"
proxy_port = 8888               # Fixed port

# Optional: validate IP format
try:
    parts = proxy_ip.split('.')
    if len(parts) != 4 or not all(p.isdigit() and 0 <= int(p) <= 255 for p in parts):
        raise ValueError
except:
    print("Error: Invalid IP address:", proxy_ip)
    sys.exit(2)

print(f"Starting proxy server on {proxy_ip}:{proxy_port}")

# ================================
# 2. Create and bind server socket
# ================================
tcpSerSock = socket(AF_INET, SOCK_STREAM)
tcpSerSock.setsockopt(SOL_SOCKET, SO_REUSEADDR, 1)
tcpSerSock.bind((proxy_ip, proxy_port))
tcpSerSock.listen(5)
print("Proxy is ready to serve...\n")

# ================================
# 3. Main server loop
# ================================
while True:
    try:
        print("Waiting for a new connection...")
        tcpCliSock, addr = tcpSerSock.accept()
        print(f"Connection from: {addr}")

        # Receive client request
        message = tcpCliSock.recv(4096).decode('utf-8', errors='ignore').strip()
        if not message:
            print("Empty request, closing.")
            tcpCliSock.close()
            continue

        print(f"Request:\n{message.splitlines()[0]}")

        # Extract URL from first line: GET /http://example.com/path HTTP/1.1
        request_line = message.splitlines()[0]
        if not request_line.startswith("GET"):
            tcpCliSock.send(b"HTTP/1.0 400 Bad Request\r\n\r\n")
            tcpCliSock.close()
            continue

        url = request_line.split()[1]
        if url.startswith('/'):
            url = url[1:]  # Remove leading '/'

        # ================================
        # 4. Parse host and path from URL
        # ================================
        if "://" in url:
            scheme, rest = url.split("://", 1)
            if "/" not in rest:
                host_path = rest + "/"
            else:
                host_path = rest
        else:
            host_path = url if "/" in url else url + "/"

        # Split host and path
        if ":" in host_path.split("/")[0]:
            host, port_str = host_path.split("/")[0].split(":")
            port = int(port_str)
            path = "/" + "/".join(host_path.split("/")[1:])
        else:
            host = host_path.split("/")[0]
            port = 80
            path = "/" + "/".join(host_path.split("/")[1:]) if "/" in host_path else "/"

        if not path:
            path = "/"

        print(f"Host: {host}, Port: {port}, Path: {path}")

        # ================================
        # 5. Create safe cache filename
        # ================================
        cache_key = (host + path).replace("/", "_").strip("_")
        if not cache_key:
            cache_key = "index"
        cache_file = cache_key

        # ================================
        # 6. Try cache hit
        # ================================
        cache_hit = False
        try:
            with open(cache_file, "rb") as f:
                cached_data = f.read()
                cache_hit = True

            print(f"Cache HIT: {cache_file}")

            # Send response
            tcpCliSock.send(b"HTTP/1.0 200 OK\r\n")
            tcpCliSock.send(b"Content-Type: application/octet-stream\r\n\r\n")
            tcpCliSock.send(cached_data)

        except FileNotFoundError:
            cache_hit = False

        # ================================
        # 7. Cache miss → fetch from origin
        # ================================
        if not cache_hit:
            print(f"Cache MISS: fetching from {host}{path}")
            try:
                # Connect to origin server
                origin_sock = socket(AF_INET, SOCK_STREAM)
                origin_sock.settimeout(10)
                origin_sock.connect((host, port))

                # Build proper HTTP request
                http_request = f"GET {path} HTTP/1.0\r\nHost: {host}\r\nConnection: close\r\n\r\n"
                origin_sock.send(http_request.encode())

                # Receive response
                response = b""
                while True:
                    data = origin_sock.recv(4096)
                    if not data:
                        break
                    response += data
                    tcpCliSock.send(data)  # Stream to client

                # Save to cache
                with open(cache_file, "wb") as f:
                    f.write(response)

                print(f"Cached: {cache_file} ({len(response)} bytes)")

                origin_sock.close()

            except Exception as e:
                print(f"Error fetching {host}{path}: {e}")
                error_msg = b"HTTP/1.0 502 Bad Gateway\r\n\r\n"
                try:
                    tcpCliSock.send(error_msg)
                except:
                    pass
        else:
            print("Served from cache.")

        # Close client connection
        tcpCliSock.close()

    except KeyboardInterrupt:
        print("\nShutting down proxy server...")
        break
    except Exception as e:
        print(f"Unexpected error: {e}")
        try:
            tcpCliSock.close()
        except:
            pass

# ================================
# 8. Cleanup
# ================================
tcpSerSock.close()
print("Proxy server stopped.")