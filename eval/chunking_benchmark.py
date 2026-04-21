"""
Chunking strategy benchmark.

Compares all available chunking strategies on a set of sample documents
and reports key quality metrics:

  - avg_chunks:    average number of chunks produced per document
  - avg_tokens:    average token count per chunk
  - coherence:     intra-chunk topic coherence (higher = sentences within
                   a chunk share vocabulary — i.e. stay on-topic)
  - boundary_overlap: inter-chunk topic overlap (lower = cleaner topic
                   transitions between adjacent chunks)

Usage:
    python -m eval.chunking_benchmark                    # benchmark all strategies
    python -m eval.chunking_benchmark --strategy FIXED_SIZE  # single strategy
    python -m eval.chunking_benchmark --save             # save result to eval/results/
"""

import argparse
import math
import re
import sys
from datetime import datetime
from pathlib import Path

EVAL_DIR = Path(__file__).parent
RESULTS_DIR = EVAL_DIR / "results"


# ---------------------------------------------------------------------------
# Text helpers (no external deps)
# ---------------------------------------------------------------------------


def _tokenize(text: str) -> set[str]:
    return set(re.findall(r"\b\w+\b", text.lower()))


def _token_overlap(a: str, b: str) -> float:
    ta, tb = _tokenize(a), _tokenize(b)
    if not ta or not tb:
        return 0.0
    inter = ta & tb
    return len(inter) / (math.sqrt(len(ta)) * math.sqrt(len(tb)))


# ---------------------------------------------------------------------------
# Sample documents — pulled from the eval dataset so no extra data file needed
# ---------------------------------------------------------------------------

_SAMPLE_DOCS = [
    # Biology
    (
        "Mitochondria and Cellular Respiration",
        """
Mitochondria are membrane-bound organelles found in the cytoplasm of eukaryotic cells.
They generate most of the cell's supply of adenosine triphosphate (ATP), used as a source
of chemical energy. Mitochondria are sometimes described as the powerhouses of the cell.

The process of cellular respiration involves three main stages: glycolysis, the citric acid
cycle, and oxidative phosphorylation. Glycolysis occurs in the cytoplasm and converts one
molecule of glucose into two molecules of pyruvate, producing a small amount of ATP and NADH.

The pyruvate is then transported into the mitochondrial matrix, where the citric acid cycle
(also known as the Krebs cycle) takes place. This cycle oxidizes acetyl-CoA, generating
CO2, NADH, FADH2, and a small amount of ATP. The NADH and FADH2 produced in the previous
stages are used in oxidative phosphorylation, which occurs in the inner mitochondrial
membrane. Electrons from NADH and FADH2 are passed along the electron transport chain,
generating a proton gradient that drives ATP synthesis via ATP synthase.

Mitochondria also play critical roles in calcium signaling, thermogenesis, apoptosis
(programmed cell death), and reactive oxygen species (ROS) production. They have their own
circular DNA (mtDNA) and replicate independently of the cell cycle, supporting the
endosymbiotic theory that mitochondria evolved from ancient proteobacteria.
        """.strip(),
    ),
    # Computer Science
    (
        "Data Structures: Trees and Graphs",
        """
A tree is a hierarchical data structure consisting of nodes connected by edges, with a
single root node at the top. Each node may have zero or more child nodes, but every node
(except the root) has exactly one parent. Trees are widely used for representing
hierarchical relationships such as file systems, organizational charts, and expression
parsing.

Binary trees are a special case where each node has at most two children (left and right).
Binary search trees (BST) maintain the invariant that all keys in the left subtree are
less than the node's key, and all keys in the right subtree are greater. This property
enables O(log n) average-case search, insertion, and deletion. However, in the worst case
(a degenerate tree that degrades to a linked list), operations take O(n). Self-balancing
trees like AVL trees and red-black trees maintain O(log n) in the worst case by
restructuring after insertions and deletions.

Graphs are more general data structures that consist of vertices (nodes) and edges
connecting them. Unlike trees, graphs can have cycles and multiple connected components.
Directed graphs (digraphs) have edges with a direction, while undirected graphs do not.
Weighted graphs assign a cost or distance to each edge.

Common graph algorithms include Breadth-First Search (BFS), which explores all neighbors
at the current depth before moving to the next level (useful for shortest paths in
unweighted graphs), and Depth-First Search (DFS), which explores as far as possible
along a branch before backtracking. Dijkstra's algorithm finds shortest paths in
non-negative weighted graphs in O((V + E) log V) using a priority queue.
        """.strip(),
    ),
    # History
    (
        "The Industrial Revolution",
        """
The Industrial Revolution, which began in Britain in the late 18th century and spread
to Europe and North America through the 19th century, was a period of massive
technological, economic, and social transformation.

Key innovations included the steam engine (perfected by James Watt in 1765), which
provided a reliable and portable power source that mechanized industries previously
dependent on water or animal power. The textile industry was among the first to be
industrialized, with inventions like the spinning jenny (Hargreaves, 1764), the water
frame (Arkwright, 1769), and the power loom (Cartwright, 1785) dramatically increasing
production capacity.

Iron and steel production advanced through the puddling process and later the Bessemer
converter (1856), enabling cheaper mass production of structural materials. Railways,
enabled by the steam locomotive, transformed transportation — goods and people could
travel faster and more cheaply than ever before, integrating national markets and
enabling the development of factory-based manufacturing concentrated in urban centers.

The social consequences were profound. Urbanization accelerated as workers migrated
from rural areas to factory towns. Child labor was widespread in early industrial
settings. Working conditions were often dangerous and hours were long. These conditions
gradually gave rise to labor movements, trade unions, and eventually regulatory reforms
like Britain's Factory Acts (1833, 1844, 1847) limiting working hours and child labor.

The Industrial Revolution fundamentally altered the relationship between humans and
nature, dramatically increasing resource extraction, energy consumption, and pollution —
laying the foundations for modern industrial economies and their environmental impacts.
        """.strip(),
    ),
    # Physics
    (
        "Quantum Mechanics Fundamentals",
        """
Quantum mechanics is the branch of physics that describes the behavior of matter and
energy at the atomic and subatomic scale. It emerged in the early 20th century to
explain phenomena that classical physics could not account for, including blackbody
radiation, the photoelectric effect, and atomic spectral lines.

The central concept in quantum mechanics is the wave function, denoted ψ(x,t), which
contains all information about a quantum system. The square of the wave function's
magnitude |ψ|² gives the probability density of finding a particle at a given location.
The time evolution of the wave function is governed by the Schrödinger equation.

Heisenberg's uncertainty principle establishes a fundamental limit on how precisely
certain pairs of physical properties — particularly position (x) and momentum (p) —
can be known simultaneously: Δx·Δp ≥ ℏ/2. This is not a measurement limitation
but an intrinsic feature of quantum systems.

Wave-particle duality is another cornerstone: quantum entities exhibit both wave-like
and particle-like properties depending on the experiment. The double-slit experiment
demonstrates this: single particles (electrons, photons) create an interference pattern
when not observed, but behave like particles when which-slit information is measured.

Quantum mechanics underpins modern technology including semiconductors, lasers, magnetic
resonance imaging (MRI), and is the foundation for quantum computing, which exploits
superposition and entanglement to solve certain problems exponentially faster than
classical computers.
        """.strip(),
    ),
    # Machine Learning
    (
        "Neural Networks and Deep Learning",
        """
Artificial neural networks (ANNs) are computational models inspired by the structure
of biological neural networks in the brain. A feedforward neural network consists of
layers of artificial neurons (units): an input layer, one or more hidden layers, and
an output layer. Each connection between neurons has a learnable weight, and each
neuron applies an activation function to the weighted sum of its inputs.

Activation functions introduce non-linearity, enabling neural networks to learn
complex functions. Common choices include the sigmoid function (output in (0,1),
historically used but prone to vanishing gradients), the tanh function (output in (-1,1)),
and the Rectified Linear Unit (ReLU, f(x) = max(0,x)), which is now dominant in deep
networks due to its computational simplicity and mitigation of vanishing gradients.

Training a neural network involves minimizing a loss function (e.g., cross-entropy for
classification, mean squared error for regression) using gradient descent and
backpropagation. Backpropagation computes gradients of the loss with respect to all
weights by applying the chain rule backwards through the network. Variants of stochastic
gradient descent (Adam, RMSprop, AdaGrad) adapt the learning rate per parameter and
generally converge faster than vanilla SGD.

Deep learning refers to neural networks with many hidden layers, enabling hierarchical
feature learning. Convolutional Neural Networks (CNNs) use spatial parameter sharing
for image tasks. Recurrent Neural Networks (RNNs) and Long Short-Term Memory (LSTM)
networks handle sequential data. Transformers, using self-attention, have become the
dominant architecture for NLP tasks since 2017.
        """.strip(),
    ),
]


# ---------------------------------------------------------------------------
# Benchmark runner
# ---------------------------------------------------------------------------


def benchmark_strategy(strategy_name: str, strategy_enum, chunker, sample_docs):
    """Benchmark a single chunking strategy across sample documents."""
    all_chunks = []
    chunk_counts = []

    for _title, text in sample_docs:
        try:
            chunks = chunker.chunk_text(text, strategy_enum)
            chunk_texts = [c.content for c in chunks]
            all_chunks.extend(chunk_texts)
            chunk_counts.append(len(chunk_texts))
        except Exception as exc:
            print(f"  Warning: {strategy_name} failed on sample: {exc}", file=sys.stderr)
            chunk_counts.append(0)

    if not all_chunks:
        return {
            "strategy": strategy_name,
            "avg_chunks": 0,
            "avg_tokens": 0,
            "coherence": 0.0,
            "boundary_overlap": 0.0,
            "total_chunks": 0,
        }

    avg_chunks = sum(chunk_counts) / len(chunk_counts)
    avg_tokens = sum(len(c.split()) for c in all_chunks) / len(all_chunks)

    # Coherence: average sentence-to-sentence overlap within each chunk
    coherence_scores = []
    for chunk in all_chunks[:100]:
        sentences = re.split(r"(?<=[.!?])\s+", chunk.strip())
        if len(sentences) >= 2:
            pairs = [
                _token_overlap(sentences[i], sentences[i + 1]) for i in range(len(sentences) - 1)
            ]
            coherence_scores.append(sum(pairs) / len(pairs))
    coherence = sum(coherence_scores) / len(coherence_scores) if coherence_scores else 0.0

    # Boundary overlap: token overlap between tail of chunk[i] and head of chunk[i+1]
    boundary_scores = []
    for i in range(len(all_chunks) - 1):
        # Compare last 200 chars of chunk[i] with first 200 chars of chunk[i+1]
        tail = all_chunks[i][-200:]
        head = all_chunks[i + 1][:200]
        boundary_scores.append(_token_overlap(tail, head))
    boundary = sum(boundary_scores) / len(boundary_scores) if boundary_scores else 0.0

    return {
        "strategy": strategy_name,
        "avg_chunks": round(avg_chunks, 1),
        "avg_tokens": round(avg_tokens, 1),
        "coherence": coherence,
        "boundary_overlap": boundary,
        "total_chunks": len(all_chunks),
    }


def run_benchmark(strategy_filter: str | None = None) -> str:
    """Run the benchmark and return a markdown report."""
    try:
        from models.document import ChunkingStrategy
        from workers.chunking import TextChunker
    except ImportError as exc:
        return f"ERROR: Cannot import chunking workers: {exc}\n\nEnsure you run this from the project root."

    chunker = TextChunker()
    strategies = [
        ("FIXED_SIZE", ChunkingStrategy.FIXED_SIZE),
        ("SLIDING_WINDOW", ChunkingStrategy.SLIDING_WINDOW),
        ("SEMANTIC_PARAGRAPH", ChunkingStrategy.SEMANTIC_PARAGRAPH),
        # SEMANTIC_EMBEDDING requires a live embedding function — skipped in offline benchmark
    ]

    if strategy_filter:
        strategies = [(n, s) for n, s in strategies if n == strategy_filter.upper()]
        if not strategies:
            return f"Unknown strategy: {strategy_filter}. Choices: FIXED_SIZE, SLIDING_WINDOW, SEMANTIC_PARAGRAPH"

    results = []
    for name, strategy_enum in strategies:
        result = benchmark_strategy(name, strategy_enum, chunker, _SAMPLE_DOCS)
        results.append(result)

    timestamp = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
    n_docs = len(_SAMPLE_DOCS)

    lines = [
        "# Chunking Strategy Benchmark",
        "",
        f"**Date**: {timestamp}",
        f"**Sample documents**: {n_docs}",
        "**Topics**: biology, computer science, history, physics, machine learning",
        "",
        "## Results",
        "",
        "| Strategy | Avg Chunks/Doc | Avg Tokens/Chunk | Total Chunks | Coherence (↑) | Boundary Overlap (↓) |",
        "|----------|---------------|------------------|--------------|---------------|----------------------|",
    ]
    for r in results:
        lines.append(
            f"| {r['strategy']} | {r['avg_chunks']} | {r['avg_tokens']} | "
            f"{r['total_chunks']} | {r['coherence']:.3f} | {r['boundary_overlap']:.3f} |"
        )

    # Determine best strategy per metric
    if len(results) > 1:
        best_coherence = max(results, key=lambda r: r["coherence"])
        best_boundary = min(results, key=lambda r: r["boundary_overlap"])

        lines.extend(
            [
                "",
                "## Analysis",
                "",
                f"- **Best coherence**: `{best_coherence['strategy']}` ({best_coherence['coherence']:.3f}) — "
                f"sentences within chunks share more vocabulary, suggesting tighter topic focus.",
                f"- **Cleanest boundaries**: `{best_boundary['strategy']}` ({best_boundary['boundary_overlap']:.3f}) — "
                f"adjacent chunks have less overlap, indicating cleaner topic transitions.",
            ]
        )

    lines.extend(
        [
            "",
            "## Metric Definitions",
            "",
            "| Metric | Description | Target |",
            "|--------|-------------|--------|",
            "| Avg Chunks/Doc | Mean number of chunks produced per document | Depends on use case |",
            "| Avg Tokens/Chunk | Mean word count per chunk | 100–300 for retrieval |",
            "| Coherence (↑) | Token overlap between adjacent sentences in a chunk | Higher is better |",
            "| Boundary Overlap (↓) | Token overlap at chunk boundaries | Lower is better |",
            "",
            "> **Note**: SEMANTIC_EMBEDDING strategy requires a live embedding function and is",
            "> not benchmarked here. Run `python -m eval.run_eval --compare-strategies` to",
            "> include it with the evaluation dataset's context fields as sample text.",
        ]
    )

    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Benchmark chunking strategies on representative sample documents"
    )
    parser.add_argument(
        "--strategy",
        type=str,
        help="Benchmark only this strategy (FIXED_SIZE, SLIDING_WINDOW, SEMANTIC_PARAGRAPH)",
    )
    parser.add_argument(
        "--save",
        action="store_true",
        help="Save the report to eval/results/chunking_benchmark_<timestamp>.md",
    )
    args = parser.parse_args()

    report = run_benchmark(strategy_filter=args.strategy)
    print(report)

    if args.save:
        RESULTS_DIR.mkdir(exist_ok=True)
        ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        out_path = RESULTS_DIR / f"chunking_benchmark_{ts}.md"
        out_path.write_text(report)
        print(f"\nSaved to: {out_path}", file=sys.stderr)


if __name__ == "__main__":
    main()
