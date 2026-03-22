document.addEventListener('DOMContentLoaded', () => {
    const syncBtn = document.getElementById('syncBtn');
    const searchBtn = document.getElementById('searchBtn');
    const statusDiv = document.getElementById('status');
    const resultArea = document.getElementById('resultArea');
    const queryInput = document.getElementById('queryInput');


    // Recall / Search Handler
    searchBtn.addEventListener('click', async () => {
        const query = queryInput.value;
        if (!query) {
            statusDiv.textContent = "Status: Please enter a query";
            return;
        }

        statusDiv.textContent = "Status: 🧠 Searching Brain...";
        resultArea.value = "Thinking...";

        try {
            // Call Local Server
            const settings = await chrome.storage.sync.get(["apiKey"]);
            const apiKey = settings.apiKey || "dev-secret";
            const response = await fetch('http://localhost:8742/api/v1/recall', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-API-Key': apiKey
                },
                body: JSON.stringify({ query: query, limit: 5 })
            });

            if (!response.ok) {
                throw new Error(`Server Error: ${response.status}`);
            }

            const data = await response.json();

            if (data.status === "success") {
                // Display Result
                resultArea.value = data.injection_text;

                // Auto-Copy
                await navigator.clipboard.writeText(data.injection_text);
                statusDiv.textContent = "Status: ✅ Copied to Clipboard!";
            } else {
                statusDiv.textContent = "Status: ❌ Search Failed";
            }
        } catch (err) {
            console.error(err);
            statusDiv.textContent = "Status: ❌ Server Offline?";
            resultArea.value = "Error: Is the python server running at port 8742?";
        }
    });

    syncBtn.addEventListener('click', async () => {
        statusDiv.textContent = "Status: Requesting Sync...";

        try {
            const response = await chrome.runtime.sendMessage({ action: "MANUAL_SYNC" });
            if (response && response.status === "started") {
                statusDiv.textContent = "Status: Sync Started!";
                setTimeout(() => {
                    statusDiv.textContent = "Status: Idle";
                }, 2000);
            } else {
                statusDiv.textContent = "Status: Failed (No Active Tab?)";
            }
        } catch (e) {
            statusDiv.textContent = "Status: Error " + e.message;
        }
    });
});
