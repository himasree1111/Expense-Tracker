import streamlit as st


_passkey_component = None


def get_passkey_component():
    global _passkey_component
    if _passkey_component is not None:
        return _passkey_component

    _passkey_component = st.components.v2.component(
        "expense_tracker.passkey",
    html="""
        <button id="passkey-action" type="button"></button>
        <div id="passkey-status" role="status"></div>
    """,
    css="""
        #passkey-action {
            border: 1px solid var(--st-primary-color);
            border-radius: 0.5rem;
            padding: 0.55rem 1rem;
            color: var(--st-primary-color);
            background: transparent;
            font: inherit;
            cursor: pointer;
        }
        #passkey-action:disabled {
            opacity: 0.6;
            cursor: wait;
        }
        #passkey-status {
            margin-top: 0.4rem;
            color: var(--st-text-color);
            font: inherit;
        }
    """,
    js="""
        export default function({ parentElement, data, setStateValue }) {
            const button = parentElement.querySelector("#passkey-action");
            const status = parentElement.querySelector("#passkey-status");
            button.textContent = data.label;
            button.disabled = false;

            const decode = (value) => {
                const base64 = value.replace(/-/g, "+").replace(/_/g, "/");
                const padded = base64 + "=".repeat((4 - base64.length % 4) % 4);
                const binary = atob(padded);
                return Uint8Array.from(binary, (char) => char.charCodeAt(0)).buffer;
            };
            const encode = (value) => {
                const bytes = new Uint8Array(value);
                let binary = "";
                bytes.forEach((byte) => { binary += String.fromCharCode(byte); });
                return btoa(binary).replace(/\\+/g, "-").replace(/\\//g, "_").replace(/=+$/g, "");
            };
            const prepareOptions = (options) => {
                options.challenge = decode(options.challenge);
                if (options.user) options.user.id = decode(options.user.id);
                for (const key of ["allowCredentials", "excludeCredentials"]) {
                    if (options[key]) {
                        options[key] = options[key].map((item) => ({
                            ...item,
                            id: decode(item.id),
                        }));
                    }
                }
                return options;
            };

            button.onclick = async () => {
                button.disabled = true;
                status.textContent = "Waiting for your device…";
                try {
                    if (!window.PublicKeyCredential || !navigator.credentials) {
                        throw new Error("This browser does not support passkeys.");
                    }
                    const options = prepareOptions(JSON.parse(data.options));
                    const credential = data.operation === "register"
                        ? await navigator.credentials.create({ publicKey: options })
                        : await navigator.credentials.get({ publicKey: options });
                    const response = credential.response;
                    const result = {
                        id: credential.id,
                        rawId: encode(credential.rawId),
                        type: credential.type,
                        authenticatorAttachment: credential.authenticatorAttachment,
                        clientExtensionResults: credential.getClientExtensionResults(),
                        response: {
                            clientDataJSON: encode(response.clientDataJSON),
                        },
                    };
                    if (data.operation === "register") {
                        result.response.attestationObject = encode(response.attestationObject);
                        result.response.transports = response.getTransports
                            ? response.getTransports()
                            : [];
                    } else {
                        result.response.authenticatorData = encode(response.authenticatorData);
                        result.response.signature = encode(response.signature);
                        result.response.userHandle = response.userHandle
                            ? encode(response.userHandle)
                            : null;
                    }
                    setStateValue("credential", result);
                    status.textContent = "Passkey response received.";
                } catch (error) {
                    setStateValue("error", error.name === "NotAllowedError"
                        ? "Passkey request was cancelled or timed out."
                        : (error.message || "Passkey request failed."));
                    status.textContent = error.message || "Passkey request failed.";
                } finally {
                    button.disabled = false;
                }
            };
        }
    """,
    )
    return _passkey_component


def render_passkey(label, operation, options, key):
    """Mount the browser ceremony and return its state to Streamlit."""
    return get_passkey_component()(
        data={"label": label, "operation": operation, "options": options},
        key=key,
    )
