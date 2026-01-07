
import React, { useState } from 'react';
import GraphViz from './GraphViz';
import ReactMarkdown from 'react-markdown';


const Popup = () => {
    const [query, setQuery] = useState('');
    const [status, setStatus] = useState('Status: Idle');
    const [resultText, setResultText] = useState('');
    const [graphData, setGraphData] = useState({ nodes: [], links: [] });
    const [isLoading, setIsLoading] = useState(false);

    // Brief State
    const [view, setView] = useState('recall'); // 'recall' or 'brief'
    const [brief, setBrief] = useState('');

    const loadBrief = async () => {
        setView('brief');
        if (!brief) {
            setBrief('Generating daily digest...');
            try {
                const res = await fetch('http://localhost:8742/api/v1/brief');
                const data = await res.json();
                if (data.status === 'success') {
                    setBrief(data.brief);
                } else {
                    setBrief('Failed to load brief.');
                }
            } catch (e) {
                setBrief('Error connecting to server.');
            }
        }
    };


    const handleSearch = async () => {
        if (!query) {
            setStatus("Status: Please enter a query");
            return;
        }

        setStatus("Status: 🧠 Searching Brain...");
        setResultText("Thinking...");
        setIsLoading(true);
        setGraphData({ nodes: [], links: [] });

        try {
            const response = await fetch('http://localhost:8742/api/v1/recall', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ query: query, limit: 5 })
            });

            if (!response.ok) throw new Error(`Server Error: ${response.status}`);

            const data = await response.json();

            if (data.status === "success") {
                setResultText(data.injection_text);
                setStatus("Status: ✅ Copied to Clipboard!");

                // Use structured graph data from API
                if (data.graph_data && data.graph_data.nodes && data.graph_data.nodes.length > 0) {
                    setGraphData(data.graph_data);
                } else {
                    // Fallback
                    setGraphData({ nodes: [], links: [] });
                }

                await navigator.clipboard.writeText(data.injection_text);
            } else {
                setStatus("Status: ❌ Search Failed");
            }
        } catch (err) {
            console.error(err);
            setStatus(`Status: ❌ Error: ${err.message}`);
            setResultText("Error: Is the python server running at port 8742?");
        } finally {
            setIsLoading(false);
        }
    };

    const handleSync = async () => {
        setStatus("Status: Requesting Sync...");
        try {
            // Need to wrap in try-catch for chrome API in case we are running in normal browser (dev mode)
            if (typeof chrome !== 'undefined' && chrome.runtime) {
                const response = await chrome.runtime.sendMessage({ action: "MANUAL_SYNC" });
                if (response && response.status === "started") {
                    setStatus("Status: Sync Started!");
                    setTimeout(() => setStatus("Status: Idle"), 2000);
                } else {
                    setStatus("Status: Failed (No Active Tab?)");
                }
            } else {
                setStatus("Status: API unavailable (Dev Mode)");
            }
        } catch (e) {
            setStatus("Status: Error " + e.message);
        }
    };

    const handleNodeClick = (node) => {
        // Copy node content
        navigator.clipboard.writeText(node.full_text);
        setStatus(`Status: Copied "${node.type}" to clipboard!`);
    };

    return (
        <div style={{ padding: '10px', width: '350px', fontFamily: 'sans-serif' }}>
            <h3 style={{ marginBottom: '10px' }}>ContextOS Ingestor</h3>

            <div className="tabs" style={{ display: 'flex', gap: '10px', marginBottom: '10px' }}>
                <button
                    onClick={() => setView('recall')}
                    style={{ flex: 1, padding: '5px', borderRadius: '4px', border: '1px solid #ccc', backgroundColor: view === 'recall' ? '#e0e0e0' : 'white', cursor: 'pointer' }}
                >
                    🧠 Recall
                </button>
                <button
                    onClick={loadBrief}
                    style={{ flex: 1, padding: '5px', borderRadius: '4px', border: '1px solid #ccc', backgroundColor: view === 'brief' ? '#e0e0e0' : 'white', cursor: 'pointer' }}
                >
                    ☀️ Morning Brief
                </button>
            </div>

            {view === 'brief' && (
                <div className="brief-container" style={{ maxHeight: '400px', overflowY: 'auto', padding: '10px', border: '1px solid #eee', borderRadius: '4px' }}>
                    <ReactMarkdown>{brief}</ReactMarkdown>
                </div>
            )}

            {view === 'recall' && (
                <>


                    <div className="status" style={{
                        marginBottom: '10px', padding: '10px', borderRadius: '4px', background: '#f0f0f0'
                    }}>
                        {status}
                    </div>

                    <div style={{ marginTop: '15px', marginBottom: '15px', borderTop: '1px solid #ccc', paddingTop: '15px' }}>
                        <label style={{ display: 'block', marginBottom: '5px', fontWeight: 'bold' }}>Ask Brain:</label>
                        <input
                            type="text"
                            value={query}
                            onChange={(e) => setQuery(e.target.value)}
                            onKeyDown={(e) => e.key === 'Enter' && handleSearch()}
                            placeholder="What is Project Alpha?"
                            style={{ width: '100%', padding: '8px', boxSizing: 'border-box', marginBottom: '8px', border: '1px solid #ddd', borderRadius: '4px' }}
                        />

                        <button
                            onClick={handleSearch}
                            disabled={isLoading}
                            style={{
                                width: '100%', padding: '8px', color: 'white', border: 'none', cursor: 'pointer', borderRadius: '4px',
                                backgroundColor: isLoading ? '#ccc' : '#28a745'
                            }}
                        >
                            {isLoading ? 'Recalling...' : 'Recall Memory'}
                        </button>

                        {/* Graph Visualization */}
                        {graphData.nodes.length > 0 && (
                            <div style={{ marginTop: '10px' }}>
                                <GraphViz data={graphData} onNodeClick={handleNodeClick} />
                            </div>
                        )}

                        <textarea
                            value={resultText}
                            readOnly
                            rows="6"
                            style={{
                                width: '100%', marginTop: '10px', boxSizing: 'border-box', fontFamily: 'monospace', fontSize: '11px',
                                borderColor: '#eee'
                            }}
                            placeholder="Results will appear here..."
                        />
                    </div>
            )}


                    <button
                        onClick={handleSync}
                        style={{ width: '100%', padding: '8px', background: '#007bff', color: 'white', border: 'none', cursor: 'pointer', borderRadius: '4px' }}
                    >
                        Sync Chat Now
                    </button>

                    <div style={{ marginTop: '15px', fontSize: '12px', color: '#666', borderTop: '1px solid #eee', paddingTop: '10px' }}>
                        <strong>Privacy Notice:</strong> Heads up: Chat data is processed by OpenAI for extraction before being stored locally.
                    </div>
                </div>
            );
};

            export default Popup;
