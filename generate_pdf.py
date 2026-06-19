# generate_pdf.py
"""
Compiles the consolidated LeaderSync project documentation into a single PDF document.
Uses ReportLab to build a professional, styled document with running headers/footers,
embedded diagrams, and code structure specifications.
"""

import os
import sys
from datetime import datetime

try:
    from reportlab.lib.pagesizes import letter
    from reportlab.lib import colors
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, PageBreak, KeepTogether
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.pdfgen import canvas
except ImportError:
    print("Error: reportlab is not installed. Please run: pip install reportlab")
    sys.exit(1)

class NumberedCanvas(canvas.Canvas):
    """
    A canvas that performs a two-pass render to print accurate 
    'Page X of Y' page numbering in running footers.
    """
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_page_decorations(num_pages)
            super().showPage()
        super().save()

    def draw_page_decorations(self, page_count):
        self.saveState()
        
        # Cover page decoration (Page 1)
        if self._pageNumber == 1:
            # Draw decorative side accent bar
            self.setFillColor(colors.HexColor("#00e5ff"))  # Cyan glow accent
            self.rect(0, 0, 15, 792, fill=True, stroke=False)
            self.restoreState()
            return
            
        # Running Header
        self.setFont("Helvetica-Bold", 8)
        self.setFillColor(colors.HexColor("#1a202c"))
        self.drawString(54, 750, "LEADERSYNC: DISTRIBUTED COORDINATION PLATFORM")
        
        self.setFont("Helvetica", 8)
        self.setFillColor(colors.HexColor("#718096"))
        self.drawRightString(558, 750, "SYSTEM DOCUMENTATION & SPECIFICATIONS")
        
        # Divider Line
        self.setStrokeColor(colors.HexColor("#e2e8f0"))
        self.setLineWidth(0.75)
        self.line(54, 742, 558, 742)
        
        # Running Footer
        self.line(54, 52, 558, 52)
        self.drawString(54, 38, "Confidential - LeaderSync Cluster Coordination Project")
        
        page_text = f"Page {self._pageNumber} of {page_count}"
        self.drawRightString(558, 38, page_text)
        
        self.restoreState()


def build_pdf(filename="documentation.pdf"):
    # Base layout geometries (Letter size: 612 x 792 points)
    doc = SimpleDocTemplate(
        filename,
        pagesize=letter,
        leftMargin=54,
        rightMargin=54,
        topMargin=72,
        bottomMargin=72
    )

    styles = getSampleStyleSheet()
    
    # Custom styles palette (Charcoal, Obsidian, Cyan accents)
    primary_color = colors.HexColor("#1a202c")
    secondary_color = colors.HexColor("#2d3748")
    accent_color = colors.HexColor("#008080")  # Deep Teal
    text_color = colors.HexColor("#2d3748")
    
    title_style = ParagraphStyle(
        'CoverTitle',
        parent=styles['Heading1'],
        fontName='Helvetica-Bold',
        fontSize=32,
        leading=38,
        textColor=primary_color,
        spaceAfter=12
    )
    
    subtitle_style = ParagraphStyle(
        'CoverSubtitle',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=14,
        leading=18,
        textColor=colors.HexColor("#4a5568"),
        spaceAfter=40
    )
    
    meta_style = ParagraphStyle(
        'CoverMeta',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=10,
        leading=14,
        textColor=colors.HexColor("#718096")
    )
    
    h1_style = ParagraphStyle(
        'Heading1_Custom',
        parent=styles['Heading1'],
        fontName='Helvetica-Bold',
        fontSize=20,
        leading=24,
        textColor=primary_color,
        spaceBefore=18,
        spaceAfter=10,
        keepWithNext=True
    )

    h2_style = ParagraphStyle(
        'Heading2_Custom',
        parent=styles['Heading2'],
        fontName='Helvetica-Bold',
        fontSize=14,
        leading=18,
        textColor=secondary_color,
        spaceBefore=14,
        spaceAfter=8,
        keepWithNext=True
    )
    
    body_style = ParagraphStyle(
        'Body_Custom',
        parent=styles['BodyText'],
        fontName='Helvetica',
        fontSize=10,
        leading=14.5,
        textColor=text_color,
        spaceAfter=10
    )

    bullet_style = ParagraphStyle(
        'Bullet_Custom',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=10,
        leading=14,
        textColor=text_color,
        leftIndent=20,
        firstLineIndent=-10,
        spaceAfter=6
    )

    code_style = ParagraphStyle(
        'Code_Custom',
        parent=styles['Code'],
        fontName='Courier',
        fontSize=8.5,
        leading=11,
        textColor=colors.HexColor("#1a202c"),
        backColor=colors.HexColor("#f7fafc"),
        borderColor=colors.HexColor("#e2e8f0"),
        borderWidth=0.5,
        borderPadding=8,
        spaceAfter=10
    )

    story = []

    # ================= PAGE 1: TITLE PAGE =================
    story.append(Spacer(1, 100))
    story.append(Paragraph("LeaderSync", title_style))
    story.append(Paragraph("Distributed Coordination Platform & Consensus Simulation", subtitle_style))
    
    # Colored horizontal band
    story.append(Table([[""]], colWidths=[504], rowHeights=[4], style=TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor("#00e5ff")),
    ])))
    story.append(Spacer(1, 180))
    
    metadata_text = f"""
    <b>Document Type:</b> System Architecture, Design, and Implementation Report<br/>
    <b>Author / Student:</b> Distributed Systems Group / Krish Bhartiya<br/>
    <b>Date:</b> {datetime.now().strftime('%B %d, %Y')}<br/>
    <b>Version:</b> 1.0.0 (Release)<br/>
    <b>Github Project URL:</b> https://github.com/krishbhartiya/sd
    """
    story.append(Paragraph(metadata_text, meta_style))
    story.append(PageBreak())

    # ================= PAGE 2: PROBLEM STATEMENT & PROPOSED SOLUTION =================
    story.append(Paragraph("1. Problem Statement", h1_style))
    story.append(Paragraph(
        "Modern cloud-native systems operate across thousands of distinct compute instances, necessitating "
        "robust coordination of cluster services. Tasks like metadata mapping, schema synchronization, "
        "cluster health checking, and write routing demand a single node to act as a coordinator or 'Leader'. "
        "A failure of this leader, or its isolation due to network anomalies, leads to service disruptions.",
        body_style
    ))
    story.append(Paragraph(
        "Key challenges in distributed coordination systems include:",
        body_style
    ))
    story.append(Paragraph("• <b>Split-Brain Scenarios:</b> Under network partitions, if two partitions elect different leaders concurrently, conflicting writes will cause storage corruption.", bullet_style))
    story.append(Paragraph("• <b>Consensus Safety:</b> Ensuring that in any given epoch or 'term', at most one valid leader exists, and all committed writes are strictly linearizable.", bullet_style))
    story.append(Paragraph("• <b>Failover Latency:</b> Minimizing the time between leader crash detection and new leader election to protect service availability.", bullet_style))
    story.append(Paragraph("• <b>State Synchronization:</b> Keeping replicated log states in consensus across active nodes under packet losses and frequent crash cycles.", bullet_style))
    
    story.append(Spacer(1, 10))
    story.append(Paragraph("2. Proposed Solution", h1_style))
    story.append(Paragraph(
        "LeaderSync addresses these challenges with a custom Python-based implementation of the <b>Raft Consensus Protocol</b>. "
        "The system coordinates a cluster of five independent nodes running over TCP sockets. The design guarantees safety and partition resilience by enforcing key invariants:",
        body_style
    ))
    story.append(Paragraph("• <b>Randomized Timeout Elections:</b> Randomized timeout windows (150ms-300ms) prevent split votes, ensuring rapid electability.", bullet_style))
    story.append(Paragraph("• <b>Strict Quorum Manager:</b> A node can only be elected candidate and then leader if it receives vote responses from a majority of nodes (quorum = 3 out of 5).", bullet_style))
    story.append(Paragraph("• <b>Leader Lease Check:</b> To prevent split-brain in partitions, an active leader periodically validates its quorum. If heartbeat responses drop below the majority, the leader steps down to follower state immediately.", bullet_style))
    story.append(Paragraph("• <b>State Replication:</b> Updates must be processed by the leader, appended to its log, distributed to followers, and committed only when quorum confirms replication.", bullet_style))
    story.append(PageBreak())

    # ================= PAGE 3: SYSTEM ARCHITECTURE =================
    story.append(Paragraph("3. System Architecture", h1_style))
    story.append(Paragraph(
        "The LeaderSync platform is structured as a decoupled, multi-tiered architecture that integrates a low-latency "
        "consensus loop with an administrative web server and WebSocket telemetry stream.",
        body_style
    ))
    
    # System architecture image
    img_path = "docs/system_architecture.png"
    if os.path.exists(img_path):
        # Resize image cleanly to fit page
        img = Image(img_path, width=440, height=440)
        story.append(img)
        story.append(Spacer(1, 10))
    else:
        story.append(Paragraph("<i>[Error: system_architecture.png not found]</i>", body_style))
        
    story.append(Paragraph(
        "<b>Figure 1:</b> Detailed System Architecture of the LeaderSync platform, showcasing client-to-leader interactions, "
        "the FastAPI WebSocket broker, the simulated network partition filter, and the fully mesh-connected TCP consensus nodes.",
        ParagraphStyle('Caption', parent=styles['Normal'], fontName='Helvetica-Oblique', fontSize=8, leading=10, textColor=colors.HexColor("#718096"), alignment=1)
    ))
    story.append(PageBreak())

    # ================= PAGE 4: MODULE DESCRIPTION & TECHNOLOGY STACK =================
    story.append(Paragraph("4. Module Description", h1_style))
    
    story.append(Paragraph("<b>config.py:</b> Centralizes network configuration, port mappings for the 5-node cluster, and timing configurations (heartbeat frequency, minimum/maximum election timeouts).", bullet_style))
    story.append(Paragraph("<b>network.py:</b> Manages TCP socket connections using Python's asyncio protocol. Intercepts outgoing and incoming socket streams through a simulated partition manager to enforce connectivity groups dynamically.", bullet_style))
    story.append(Paragraph("<b>consensus.py:</b> Implements the Raft state machine logic. Coordinates election timers, processes RequestVote and AppendEntries RPC messages, replicates log entries, and manages state machine applications.", bullet_style))
    story.append(Paragraph("<b>cluster_manager.py:</b> Coordinates cluster nodes startup, shutdown, and admin triggers. Translates frontend control commands (crashes, partitions, state writes) into network state transitions.", bullet_style))
    story.append(Paragraph("<b>app.py:</b> Serves the FastAPI web endpoints, handles administration controls, mounts static directory, and manages WebSocket connections to broadcast cluster telemetry in real-time.", bullet_style))
    story.append(Paragraph("<b>static assets:</b> HTML5 dashboard framework, styled via obsidian glassmorphism, rendering node circles, partition boundaries, and running RPC particle animations.", bullet_style))

    story.append(Spacer(1, 10))
    story.append(Paragraph("5. Database & Metadata Storage Design", h1_style))
    story.append(Paragraph(
        "In a distributed coordination environment, nodes maintain metadata in a replicated log structure. "
        "LeaderSync uses a two-phase commit log approach before applying modifications to its state machine store.",
        body_style
    ))
    
    # Database structures Table
    data_schema = [
        [Paragraph("<b>Component</b>", body_style), Paragraph("<b>Data Structure & Type</b>", body_style), Paragraph("<b>Description</b>", body_style)],
        [Paragraph("Replicated Log", body_style), Paragraph("List of Dicts: <br/><code>[{term: int, command: dict}]</code>", body_style), Paragraph("Ordered sequence of transactions. Commands include Key-Value updates.", body_style)],
        [Paragraph("Metadata Store", body_style), Paragraph("Dict: <br/><code>{key: string -> value: string}</code>", body_style), Paragraph("The final committed key-value state machine applied across quorum nodes.", body_style)],
        [Paragraph("Node Consensus State", body_style), Paragraph("Variables: <br/><code>current_term, voted_for, state</code>", body_style), Paragraph("Tracks term state, granted votes, and active roles (Follower, Candidate, Leader).", body_style)]
    ]
    t = Table(data_schema, colWidths=[120, 160, 224])
    t.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor("#f7fafc")),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor("#cbd5e0")),
        ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ('BOTTOMPADDING', (0,0), (-1,-1), 8),
        ('TOPPADDING', (0,0), (-1,-1), 8),
    ]))
    story.append(t)
    
    story.append(Spacer(1, 15))
    story.append(Paragraph("6. Technology Stack", h1_style))
    story.append(Paragraph("• <b>Python 3.10+:</b> Selected for robust async I/O socket libraries (`asyncio`) and clean object structures.", bullet_style))
    story.append(Paragraph("• <b>FastAPI & Uvicorn:</b> Lightweight REST API server and high-concurrency WebSocket telemetry broadcaster.", bullet_style))
    story.append(Paragraph("• <b>ReportLab:</b> Programmatic academic PDF compilation.", bullet_style))
    story.append(Paragraph("• <b>HTML5 Canvas & CSS3:</b> Visual glassmorphism dashboard styling and real-time RPC traffic animations.", bullet_style))
    story.append(PageBreak())

    # ================= PAGE 5: IMPLEMENTATION DETAILS & LOGIC =================
    story.append(Paragraph("7. Implementation Details", h1_style))
    story.append(Paragraph(
        "The following Python snippet highlights the core AppendEntries RPC processor in "
        "<code>consensus.py</code>. This method validates the sender's term, resets the election timer, "
        "performs log consistency matching, truncates conflicting logs, and commits entries.",
        body_style
    ))
    
    code_snippet = """# consensus.py (Excerpt)
async def process_append_entries(self, data: Dict[str, Any]) -> Dict[str, Any]:
    leader_term = data["term"]
    leader_id = data["leader_id"]
    prev_log_index = data["prev_log_index"]
    prev_log_term = data["prev_log_term"]
    entries = data["entries"]
    leader_commit = data["leader_commit"]
    
    # 1. Term comparison: step down if leader_term > self.current_term
    if leader_term > self.current_term:
        self.current_term = leader_term
        self.state = "follower"
        self.voted_for = None
        self.leader_id = leader_id
        
    # 2. Reject outdated leader terms
    if leader_term < self.current_term:
        return {"term": self.current_term, "success": False}

    # Reset election timeout
    self.last_heartbeat_time = time.time()

    # 3. Check log consistency matching
    if prev_log_index >= len(self.log) or self.log[prev_log_index]["term"] != prev_log_term:
        return {"term": self.current_term, "success": False, "match_index": prev_log_index - 1}

    # 4. Append entries and truncate conflicts
    idx = prev_log_index + 1
    for entry in entries:
        if idx < len(self.log):
            if self.log[idx]["term"] != entry["term"]:
                self.log = self.log[:idx]
                self.log.append(entry)
        else:
            self.log.append(entry)
        idx += 1
        
    # 5. Commit applied changes
    if leader_commit > self.commit_index:
        self.commit_index = min(leader_commit, len(self.log) - 1)
        await self.apply_committed_entries()

    return {"term": self.current_term, "success": True, "match_index": len(self.log) - 1}"""
    
    story.append(Paragraph(code_snippet, code_style))
    story.append(Spacer(1, 10))
    story.append(Paragraph(
        "Additionally, LeaderSync guarantees resilience against split-brain scenarios using its lease manager. "
        "If a partition divides the cluster, the leader on the minority side will fail to receive responses from "
        "a majority of nodes. Within its next heartbeat sweep, it will self-demote to Follower, preventing "
        "stale data writes.",
        body_style
    ))
    story.append(PageBreak())

    # ================= PAGE 6: SCREENSHOTS & FUTURE SCOPE =================
    story.append(Paragraph("8. Visual Telemetry Dashboard", h1_style))
    story.append(Paragraph(
        "To inspect the dynamic behavior of the consensus engine, LeaderSync includes an interactive web dashboard. "
        "Below is a preview of the telemetry control center, displaying active terms, active partitions, "
        "individual node roles, log streams, and database states.",
        body_style
    ))
    
    # Dashboard Mockup Image
    mockup_path = "docs/dashboard_mockup.png"
    if os.path.exists(mockup_path):
        img_mockup = Image(mockup_path, width=440, height=330)
        story.append(img_mockup)
        story.append(Spacer(1, 10))
    else:
        story.append(Paragraph("<i>[Error: dashboard_mockup.png not found]</i>", body_style))
        
    story.append(Paragraph(
        "<b>Figure 2:</b> Interactive LeaderSync Dashboard, showcasing circular layout of the nodes, "
        "active transaction database tracking committed state, and running console debug logs.",
        ParagraphStyle('Caption2', parent=styles['Normal'], fontName='Helvetica-Oblique', fontSize=8, leading=10, textColor=colors.HexColor("#718096"), alignment=1)
    ))
    
    story.append(Spacer(1, 15))
    story.append(Paragraph("9. Future Scope", h1_style))
    story.append(Paragraph(
        "To adapt LeaderSync for enterprise production scales, several architectural upgrades are proposed:",
        body_style
    ))
    story.append(Paragraph("• <b>Disk Persistence & Write-Ahead Logs (WAL):</b> Integrating an async storage adapter (such as SQLite or RocksDB) to persist logs on disk, preventing state loss during total cluster power outages.", bullet_style))
    story.append(Paragraph("• <b>Dynamic Cluster Membership Changes:</b> Supporting dynamic additions and removals of cluster nodes without taking the coordination service offline (using joint consensus transitions).", bullet_style))
    story.append(Paragraph("• <b>Log Compaction and Snapshots:</b> Automatically generating point-in-time state machine snapshots to discard long, obsolete logs and speed up recovery times for offline nodes.", bullet_style))
    story.append(Paragraph("• <b>gRPC Messaging:</b> Transitioning from JSON-over-TCP sockets to protocol buffers and gRPC streams to minimize network latency and serialization overhead.", bullet_style))

    # Build PDF
    doc.build(story, canvasmaker=NumberedCanvas)
    print(f"Documentation compiled successfully: {filename}")


if __name__ == "__main__":
    build_pdf()
