// ContextOS Scraper
// Implements "Waterfall" logic: ID-based -> ARIA-based -> Heuristic

console.log("ContextOS Content Script Injected");

class Scraper {
    constructor() {
        this.platform = this.detectPlatform();
    }

    detectPlatform() {
        const url = window.location.href;
        if (url.includes("claude.ai")) return "claude";
        if (url.includes("chatgpt.com") || url.includes("openai.com")) return "chatgpt";
        return "unknown";
    }

    async scrape() {
        console.log(`Scraping started for platform: ${this.platform}`);

        let transcript = null;

        // Tier 1: Specific Platform Logic
        if (this.platform === "claude") {
            transcript = this.scrapeClaude();
        } else if (this.platform === "chatgpt") {
            transcript = this.scrapeChatGPT();
        }

        // Tier 2: ARIA / Structural Fallback (if Tier 1 failed or unknown platform)
        if (!transcript || transcript.messages.length === 0) {
            console.log("Tier 1 scraping failed or empty. Trying Tier 2 (ARIA)...");
            transcript = this.scrapeAria();
        }

        // Tier 3: Text Heuristic (Last Resort)
        if (!transcript || transcript.messages.length === 0) {
            console.log("Tier 2 scraping failed. Trying Tier 3 (Heuristic)...");
            transcript = this.scrapeHeuristic();
        }

        return {
            platform: this.platform,
            url: window.location.href,
            timestamp: new Date().toISOString(),
            ...transcript
        };
    }

    // --- Tier 1: Platform Specifics ---

    scrapeClaude() {
        // Claude uses specific data-test attributes often, or specific classes
        // Looking for message containers.
        // Current Claude DOM (approximate): .font-claude-message or specific data-test-id="user-message"

        const messages = [];
        // Attempt to find conversation items
        // Strategy: Look for the main chat container

        // Selector for User messages
        const userMsgs = document.querySelectorAll('div[data-test-render-count]');
        // This is tricky as identifiers change. Let's try a common structure approach for Claude.
        // Usually grouped in a list.

        const allItems = document.querySelectorAll('.font-user-message, .font-claude-message, [data-testid="user-message"]');

        if (allItems.length > 0) {
            allItems.forEach(el => {
                const isUser = el.classList.contains('font-user-message') || el.getAttribute('data-testid') === 'user-message';
                messages.push({
                    role: isUser ? "user" : "assistant",
                    content: el.innerText,
                    timestamp: new Date().toISOString() // Claude doesn't show semantic timestamps easily
                });
            });
            return { messages };
        }

        return null;
    }

    scrapeChatGPT() {
        // ChatGPT uses data-message-author-role="user" | "assistant"
        const items = document.querySelectorAll('[data-message-author-role]');

        if (items.length > 0) {
            const messages = Array.from(items).map(el => ({
                role: el.getAttribute('data-message-author-role'),
                content: el.innerText,
                timestamp: new Date().toISOString()
            }));
            return { messages };
        }
        return null;
    }

    // --- Tier 2: ARIA / Accessibility Tree ---

    scrapeAria() {
        // Look for articles, headings, or regions that might signify messages
        const messages = [];

        // Many chat apps use role="log" or "main" for the chat history
        // And role="article" or "listitem" for messages
        const articles = document.querySelectorAll('[role="article"], [role="listitem"]');

        if (articles.length > 0) {
            articles.forEach((el, index) => {
                // Naive role alternation assumption if we can't determine author
                // Often Accessibility labels explicitly say "User said:"
                const label = el.getAttribute('aria-label') || el.innerText || "";

                let role = "unknown";
                if (label.toLowerCase().includes("user") || label.toLowerCase().includes("you")) role = "user";
                if (label.toLowerCase().includes("assistant") || label.toLowerCase().includes("ai") || label.toLowerCase().includes("chatgpt") || label.toLowerCase().includes("claude")) role = "assistant";

                // If unknown, fallback to alternation starting with User (heuristic)
                if (role === "unknown") {
                    role = index % 2 === 0 ? "user" : "assistant";
                }

                messages.push({
                    role: role,
                    content: el.innerText,
                    timestamp: new Date().toISOString()
                });
            });
            return { messages };
        }
        return null;
    }

    // --- Tier 3: Heuristic (Text Density) ---

    scrapeHeuristic() {
        // Find the container with the most text text that has repeated children
        // This is a complex heuristic. For MVP, we'll try to find the biggest scrolling div.

        // 1. Find all divs
        // 2. Score them by text length
        // 3. Check if children look like list items

        // Simplified: Just grab all text separated by newlines and try to split by "User" / "AI" keywords if present?
        // Too risky. 

        // Fallback: Just return page text as one big "user" blob for analysis? No, confusing.
        // Let's look for a generic list container.

        const candidateContainers = [];
        document.querySelectorAll('div, main, section').forEach(el => {
            if (el.children.length > 5 && el.innerText.length > 500) {
                candidateContainers.push(el);
            }
        });

        candidateContainers.sort((a, b) => b.innerText.length - a.innerText.length);

        if (candidateContainers.length > 0) {
            const container = candidateContainers[0];
            const messages = [];
            Array.from(container.children).forEach((child, index) => {
                if (child.innerText.length > 10) { // filter empty spacers
                    messages.push({
                        role: index % 2 === 0 ? "user" : "assistant", // alternation assumption
                        content: child.innerText,
                        timestamp: new Date().toISOString()
                    });
                }
            });
            return { messages };
        }

        return { messages: [] };
    }
}

// Global invocation (could be triggered by message or interval)
window.contextOsScraper = new Scraper();
let lastActivityTime = Date.now();

// Monitor clicks/typing to reset idle timer
document.addEventListener('click', () => { lastActivityTime = Date.now(); });
document.addEventListener('keydown', () => { lastActivityTime = Date.now(); });

// Listen for scrape request
chrome.runtime.onMessage.addListener((request, sender, sendResponse) => {
    if (request.action === "SCRAPE_NOW") {
        window.contextOsScraper.scrape().then(data => sendResponse(data));
        return true;
    }

    if (request.action === "CHECK_IDLE") {
        // Threshold handled by background? No, background asks us.
        // We just return idle time or bool.
        const minutesIdle = (Date.now() - lastActivityTime) / 60000;
        const IDLE_LIMIT = 10;

        sendResponse({
            shouldIngest: minutesIdle >= IDLE_LIMIT,
            minutesIdle: minutesIdle
        });
        return true;
    }
});
