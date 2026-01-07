// Background Service Worker
// Handles idle detection and forwarding data to Local Server

const SERVER_URL = "http://127.0.0.1:8742/api/v1/ingest";
const IDLE_THRESHOLD_MINUTES = 10;
const ALARM_NAME = "check_inactivity";

console.log("ContextOS Background Service Worker Loaded");

chrome.runtime.onInstalled.addListener(async () => {
    // Check every minute
    chrome.alarms.create(ALARM_NAME, { periodInMinutes: 1 });

    // Create Right Click Menu
    chrome.contextMenus.create({
        id: "contextos-ingest",
        title: "Ingest to ContextOS",
        contexts: ["page", "selection"]
    });

    // Auto-inject content scripts into existing tabs to fix "Receiving end does not exist"
    await ensureContentScriptsLoaded();
});

async function ensureContentScriptsLoaded() {
    try {
        const manifest = chrome.runtime.getManifest();
        const contentScripts = manifest.content_scripts;

        if (contentScripts) {
            for (const cs of contentScripts) {
                const tabs = await chrome.tabs.query({ url: cs.matches });
                for (const tab of tabs) {
                    if (tab.status === "complete" && tab.url && !tab.url.startsWith("chrome://")) {
                        await chrome.scripting.executeScript({
                            target: { tabId: tab.id },
                            files: cs.js
                        }).catch(err => console.log(`Migration script injection failed for ${tab.url}`, err));
                    }
                }
            }
        }
    } catch (e) {
        console.error("Failed to migrate existing tabs:", e);
    }
}

// Handle Right Click
chrome.contextMenus.onClicked.addListener(async (info, tab) => {
    if (info.menuItemId === "contextos-ingest") {
        if (isValidUrl(tab.url)) {
            await triggerIngest(tab.id);
        } else {
            console.log("ContextOS: Ignored non-chat URL:", tab.url);
        }
    }
});

function isValidUrl(urlString) {
    if (!urlString) return false;
    try {
        const url = new URL(urlString);
        const allowedHosts = ["claude.ai", "chatgpt.com", "openai.com"];
        return allowedHosts.some(host => url.hostname.endsWith(host));
    } catch (e) {
        return false;
    }
}

// Inactivity Check
chrome.alarms.onAlarm.addListener(async (alarm) => {
    if (alarm.name === ALARM_NAME) {
        // Query active tab
        const tabs = await chrome.tabs.query({ active: true, currentWindow: true });
        if (tabs.length === 0) return;

        const tab = tabs[0];
        // Only target chat apps
        if (isValidUrl(tab.url)) {
            try {
                // Check idle status 
                const response = await chrome.tabs.sendMessage(tab.id, { action: "CHECK_IDLE" })
                    .catch(() => null);

                if (response && response.shouldIngest) {
                    await triggerIngest(tab.id);
                }
            } catch (e) {
                // Content script might not be loaded or error
            }
        }
    }
});

async function triggerIngest(tabId) {
    console.log(`Triggering ingestion for tab ${tabId}...`);

    // 1. Get script files dynamically from manifest to avoid hardcoding paths
    const manifest = chrome.runtime.getManifest();
    // Use the first content script definition as the scraper source
    // Robustness: ensure we have at least one content script defined
    const scriptFiles = (manifest.content_scripts && manifest.content_scripts.length > 0)
        ? manifest.content_scripts[0].js
        : ['content_scripts/scraper.js']; // Fallback

    const attemptScrape = async () => {
        const data = await chrome.tabs.sendMessage(tabId, { action: "SCRAPE_NOW" });
        if (data && data.messages && data.messages.length > 0) {
            await sendToServer(data);
            return true;
        }
        return false;
    };

    try {
        await attemptScrape();
    } catch (e) {
        // 2. Precise error checking
        const isConnectionError = e.message && (
            e.message.includes("Receiving end does not exist") ||
            e.message.includes("Could not establish connection")
        );

        if (isConnectionError) {
            console.warn("Content script disconnected. Re-injecting...", tabId);
            try {
                await chrome.scripting.executeScript({
                    target: { tabId: tabId },
                    files: scriptFiles
                });

                // 3. Wait for script to initialize
                await new Promise(r => setTimeout(r, 200));

                await attemptScrape();
            } catch (injectError) {
                console.error("Critical: Failed to re-inject scraper:", injectError);
            }
        } else {
            console.error("Unknown scraping error:", e);
        }
    }
}

async function sendToServer(data) {
    try {
        // Load API Key from storage
        const settings = await chrome.storage.sync.get(["apiKey"]);
        const apiKey = settings.apiKey || "dev-secret";

        const res = await fetch(SERVER_URL, {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "x-api-key": apiKey
            },
            body: JSON.stringify(data)
        });

        const text = await res.text();
        try {
            const json = JSON.parse(text);
            console.log("Server response:", json);
            // Visual Feedback: Green Checkmark Badge
            chrome.action.setBadgeText({ text: "✓" });
            chrome.action.setBadgeBackgroundColor({ color: "#4CAF50" });
            setTimeout(() => chrome.action.setBadgeText({ text: "" }), 2000);
        } catch (e) {
            console.error("Server returned non-JSON:", res.status, text);
            // Visual Feedback: Red Error Badge
            chrome.action.setBadgeText({ text: "!" });
            chrome.action.setBadgeBackgroundColor({ color: "#F44336" });
        }
    } catch (e) {
        console.error("Failed to send to server (Network Error):", e);
        // Visual Feedback: Red Error Badge
        chrome.action.setBadgeText({ text: "ERR" });
        chrome.action.setBadgeBackgroundColor({ color: "#FF0000" });
    }
}

// Manual Trigger via Message
chrome.runtime.onMessage.addListener((request, sender, sendResponse) => {
    if (request.action === "MANUAL_SYNC") {
        // Trigger scrape on active tab
        chrome.tabs.query({ active: true, currentWindow: true }, async (tabs) => {
            if (tabs[0]) {
                await triggerIngest(tabs[0].id);
                sendResponse({ status: "started" });
            }
        });
        return true;
    }
});
