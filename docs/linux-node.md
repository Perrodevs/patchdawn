# Connect a Linux inference node

The first target is a Linux host on a private network. This procedure assumes Linux, working SSH access and a compatible CPU build. A PS4 Slim running Linux has not been tested. There is no dependency on console APIs. No service is installed or started by PatchDawn.

## Prepare Linux

1. Choose a GGUF model and quantization from a source you trust, such as a model publisher on Hugging Face. Review the license and verify the downloaded file against the publisher's checksum. Start with a small model that supports JSON output. Leave memory for Linux, the context cache and serving overhead.
2. Check the actual Linux distribution, architecture, available RAM, storage and CPU features. Install the compiler and CMake prerequisites using your distribution's supported method. Use a reviewed llama.cpp revision and record it alongside the model checksum.
3. From the llama.cpp source directory build the CPU server. Use a single build job on a memory-constrained device.

~~~sh
git rev-parse HEAD
cmake -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --target llama-server --config Release -j 1
build/bin/llama-server --help
~~~

Follow the [upstream build instructions](https://github.com/ggml-org/llama.cpp/blob/master/docs/build.md) for your selected revision. GPU support depends on the actual drivers. Establish a CPU baseline first.

## Keep the listener private

Use a distinct random bearer credential. Store it as a single line in a file readable only by the Linux account running the server, outside project directories. Use a protected channel to put the same value in the Mac's credential store. Never paste it into chat or a slash command. Substitute actual private paths.

~~~sh
build/bin/llama-server -m "$HOME/models/model.gguf" \
  --host 127.0.0.1 --port 8080 -c 4096 \
  --api-key-file "$HOME/.config/continuum/llama.keys"
~~~

Verify the [server options](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) against your build. If the service cannot start, check the log and free memory. Do not open a public port. Leave the server in the foreground during testing.

On the Mac verify the SSH host key through a trusted channel. Replace the example SSH destination and keep this [local forward](https://man.openbsd.org/ssh#L) open in a dedicated terminal.

~~~sh
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18080:127.0.0.1:8080 user@linux-host.local
~~~

Use the machine's private IP, mDNS hostname or Tailscale name as appropriate. If port 18080 is occupied, choose another unused local port and adjust both commands. An authenticated TLS reverse proxy with a trusted certificate is an alternative. Do not disable certificate checks.

## Verify from the Mac

In another terminal, supply the credential via a dedicated environment variable for this invocation. In zsh the following example prompts without echoing or saving the value in the command line. The environment is accessible to the process and can be inherited by children. Use a trusted account.

~~~sh
read -rs 'node_key?Node credential: '
printf '\n'
CONTINUUM_NODE_LINUX="$node_key" continuum
unset node_key
~~~

Start with an empty disposable project and isolated editing mode. The registered context must match the server configuration. The commands below request discovery and a fixed benchmark with separate approvals.

~~~text
/nodes add linux http://127.0.0.1:18080/v1 key=CONTINUUM_NODE_LINUX context=4096 timeout=120 stream=off
/nodes status linux
/nodes models linux
/nodes benchmark linux
/nodes connect linux
/monitor
~~~

The local-only routing policy intentionally blocks registered endpoints, even tunnels. Select `/router manual` in this test project to opt into node use. Inspect the endpoint and model before approving a message. Validate a small read-only task, reject a second request, then close the tunnel during a disposable job. Reconnect and review `/fleet list` before `/fleet retry`. Check that finished jobs stay finished and no originals change. Record time, resident memory, temperature if available and actual tokens reported by the backend.

To test SSE add a separate alias with `stream=on`. Enable `tools=on` only after checking the model and chat template support required function calls. On failure review server logs locally and try a compatible model. Hardware telemetry is optional and requires a separate [Node Agent implementation](node-agent.md). A missing metrics route does not prevent inference.

Exit PatchDawn and stop both the SSH forward and the foreground server with Ctrl+C when finished. Use `/nodes remove linux` to forget a registration. Revoke the key on the server if it may have been disclosed.
