RESPONSIVE_CSS = """
.search-layout {
    align-items: flex-start;
    flex-wrap: wrap !important;
}
.search-layout > .search-query {
    flex: 2 1 420px;
    min-width: 0 !important;
}
.search-layout > .search-options {
    flex: 1 1 320px;
    min-width: 0 !important;
}
.results-output,
.results-output * {
    min-width: 0;
}
.results-output .results-table {
    overflow-wrap: anywhere;
}
.db-actions-row {
    align-items: stretch !important;
    flex-wrap: wrap !important;
}
.db-actions-row > button {
    flex: 1 1 240px;
}
#indexing-modal,
#confirm-delete-modal {
    position: fixed !important;
    inset: 0 !important;
    z-index: 10000 !important;
    box-sizing: border-box;
    width: 100vw !important;
    height: 100vh !important;
    min-height: 100vh !important;
    align-items: center;
    justify-content: center;
    overflow: hidden !important;
    padding: 1rem !important;
    background: rgba(0, 0, 0, 0.55) !important;
    backdrop-filter: blur(2px);
    pointer-events: auto;
}
#indexing-modal .indexing-modal-card,
#confirm-delete-modal .indexing-modal-card {
    width: min(calc(100vw - 2rem), 28rem) !important;
    max-width: 100%;
    height: auto !important;
    min-height: 0 !important;
    flex: 0 0 auto !important;
    align-items: center;
    gap: 0.65rem !important;
    padding: 1rem !important;
    border-radius: 0.75rem;
    background: var(--block-background-fill);
    color: var(--body-text-color);
    text-align: center;
    box-shadow: 0 1rem 3rem rgba(0, 0, 0, 0.25);
}
#indexing-modal .indexing-title {
    max-height: 40vh;
    overflow-y: auto;
    overflow-wrap: anywhere;
}
#indexing-modal .indexing-title p,
#indexing-modal .indexing-elapsed p,
#confirm-delete-modal .indexing-title p {
    margin: 0;
}
#indexing-modal .indexing-title p,
#confirm-delete-modal .indexing-title p {
    text-align: center;
}
.indexing-spinner {
    width: 1.5rem;
    height: 1.5rem;
    margin: 0 auto;
    border: 3px solid rgba(127, 127, 127, 0.3);
    border-top-color: #2563eb;
    border-radius: 50%;
    animation: indexing-spinner-rotation 0.8s linear infinite;
}
@keyframes indexing-spinner-rotation {
    to {
        transform: rotate(360deg);
    }
}
@media (max-width: 768px) {
    .search-layout > .search-query,
    .search-layout > .search-options {
        flex-basis: 100%;
    }
}
@media (max-width: 640px) {
    .gradio-container h1 {
        font-size: 1.6rem !important;
        line-height: 1.25;
    }
    .results-output .results-scroll {
        overflow-x: visible !important;
    }
    .results-output .results-table,
    .results-output .results-table tbody {
        display: block;
        width: 100%;
    }
    .results-output .results-table thead {
        display: none;
    }
    .results-output .results-table tr {
        display: block;
        margin-bottom: 12px;
        padding: 6px;
        border: 1px solid #d1d5db;
        border-radius: 8px;
    }
    .results-output .results-table td {
        display: grid;
        grid-template-columns: minmax(5rem, 0.4fr) minmax(0, 1fr);
        gap: 8px;
        width: auto !important;
        padding: 8px 4px;
        overflow-wrap: anywhere;
    }
    .results-output .results-table td::before {
        content: attr(data-label);
        font-weight: 600;
    }
    .results-output .results-table td:not([data-label])::before {
        content: none;
    }
    .results-output .results-table td:last-child {
        display: block;
    }
    .results-output .results-table td:last-child::before {
        display: block;
        margin-bottom: 6px;
    }
}
"""