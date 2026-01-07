
import React, { useRef, useEffect } from 'react';
import ForceGraph2D from 'react-force-graph-2d';

// Visual Logic Config
const NODE_TYPES = {
    Person: { color: '#4CAF50', shape: 'circle', radius: 6 }, // Green
    Fact: { color: '#2196F3', shape: 'circle', radius: 4 }, // Blue
    Artifact: { color: '#FF9800', shape: 'rect', radius: 8 }, // Orange (Square)
    Project: { color: '#9C27B0', shape: 'circle', radius: 7 },  // Purple
    Step: { color: '#9D00FF', shape: 'triangle', radius: 6 }, // Deep Purple (Action)
    Entity: { color: '#607D8B', shape: 'circle', radius: 5 } // Grey (Generic Entity)
};

const GraphViz = ({ data, onNodeClick }) => {
    const graphRef = useRef();

    // 1. Resize observer to fit graph in popup container
    useEffect(() => {
        if (graphRef.current) {
            graphRef.current.d3Force('charge').strength(-120); // Spread nodes out
            graphRef.current.d3Force('link').distance(50);     // Link length
        }
    }, []);

    // 2. Custom Node Renderer (Crucial for Artifact distinction)
    const paintNode = (node, ctx, globalScale) => {
        // Default to Fact if type unknown
        const typeKey = Object.keys(NODE_TYPES).find(key => key.toLowerCase() === (node.type || '').toLowerCase()) || 'Fact';
        const typeStyle = NODE_TYPES[typeKey] || NODE_TYPES.Fact;

        const label = node.name || (node.text ? node.text.slice(0, 10) + '...' : 'Unknown');
        const fontSize = 12 / globalScale;

        ctx.fillStyle = typeStyle.color;

        // Draw Shape
        if (typeStyle.shape === 'rect') {
            // Artifacts are squares
            const size = typeStyle.radius * 2;
            ctx.fillRect(node.x - size / 2, node.y - size / 2, size, size);

            // Draw "Package" icon detail (optional line)
            ctx.strokeStyle = '#FFF';
            ctx.lineWidth = 1 / globalScale; // Keep line thin
            ctx.beginPath();
            ctx.moveTo(node.x - size / 2, node.y);
            ctx.lineTo(node.x + size / 2, node.y);
            ctx.stroke();

        } else if (typeStyle.shape === 'triangle') {
            // Steps are triangles
            const size = typeStyle.radius * 2.2; // Slightly larger for visual balance
            ctx.beginPath();
            ctx.moveTo(node.x, node.y - size / 2); // Top
            ctx.lineTo(node.x + size / 2, node.y + size / 2); // Bottom Right
            ctx.lineTo(node.x - size / 2, node.y + size / 2); // Bottom Left
            ctx.closePath();
            ctx.fill();
        } else {
            // Everything else is a circle
            ctx.beginPath();
            ctx.arc(node.x, node.y, typeStyle.radius, 0, 2 * Math.PI, false);
            ctx.fill();
        }

        // Draw Label (only if zoomed in or hovered)
        if (globalScale > 1.2) {
            ctx.font = `${fontSize}px Sans-Serif`;
            ctx.textAlign = 'center';
            ctx.textBaseline = 'middle';
            ctx.fillStyle = '#333'; // Text color
            ctx.fillText(label, node.x, node.y + typeStyle.radius + 4);
        }
    };

    return (
        <div className="graph-container" style={{ border: '1px solid #eee', borderRadius: '8px', overflow: 'hidden' }}>
            <ForceGraph2D
                ref={graphRef}
                width={350}  // Fits standard extension width
                height={250}
                graphData={data}
                nodeLabel="full_text" // Tooltip shows full content
                nodeCanvasObject={paintNode}
                onNodeClick={(node) => {
                    // Center view on click
                    graphRef.current.centerAt(node.x, node.y, 400);
                    graphRef.current.zoom(2.5, 400);
                    onNodeClick(node);
                }}
                linkColor={() => '#ddd'} // Subtle links
                backgroundColor="#fafafa"
            />
        </div>
    );
};

export default GraphViz;
