const chatForm = document.getElementById("chat-form");
const messageInput = document.getElementById("message-input");
const chatBox = document.getElementById("chat-box");

const addMessage = (cls, text) => {
    const p = Object.assign(document.createElement("p"), { className: cls, textContent: text });
    chatBox.appendChild(p);
    chatBox.scrollTop = chatBox.scrollHeight;
};

const getCookie = (name) => {
    const match = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
    return match ? decodeURIComponent(match[1]) : null;
};

chatForm?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const message = messageInput.value.trim();
    if (!message) return;

    addMessage("user-message", `You: ${message}`);
    messageInput.value = "";

    try {
        const res = await fetch("/ai/send-message/", {
            method: "POST",
            headers: {
                "Content-Type": "application/x-www-form-urlencoded",
                "X-CSRFToken": getCookie("csrftoken")
            },
            body: new URLSearchParams({ message })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || "Something went wrong");
        addMessage("ai-message", `BookHub AI: ${data.response}`);
    } catch (err) {
        console.error(err);
        addMessage("ai-message", err.message);
    }
});
