import type { PaperGraph } from "@/types/papergraph";

export const SAMPLE_PAPER_GRAPH: PaperGraph = {
  arxiv_id: "1706.03762",
  arxiv_version: "v7",
  content_hash:
    "2c26b46b68ffc68ff99b453c1d30413413422d706483bfa0f98a5e886266e7ae",
  title: "Attention Is All You Need",
  authors: [
    "Ashish Vaswani",
    "Noam Shazeer",
    "Niki Parmar",
    "Jakob Uszkoreit",
    "Llion Jones",
    "Aidan N. Gomez",
    "Lukasz Kaiser",
    "Illia Polosukhin",
  ],
  published: "2017-06-12",
  abstract:
    "We propose the Transformer, a model architecture eschewing recurrence and relying entirely on an attention mechanism to draw global dependencies between input and output, achieving superior translation quality while being significantly more parallelizable.",
  nodes: [
    {
      id: "sequential_bottleneck",
      label: "Sequential RNN Bottleneck",
      type: "problem",
      summary:
        "Recurrent models process tokens sequentially, preventing parallelization across long training sequences and increasing path length between distant positions.",
      latex: null,
      source_quote:
        "This inherently sequential nature precludes parallelization within training examples.",
      page_number: 2,
      quote_verified: true,
    },
    {
      id: "transformer_arch",
      label: "Transformer Architecture",
      type: "methodology",
      summary:
        "Encoder-decoder architecture built solely from stacked self-attention and pointwise feed-forward layers without recurrence or convolutions.",
      latex: null,
      source_quote:
        "The Transformer follows this overall architecture using stacked self-attention and point-wise, fully connected layers.",
      page_number: 3,
      quote_verified: true,
    },
    {
      id: "scaled_dot_product",
      label: "Scaled Dot-Product Attention",
      type: "equation",
      summary:
        "Computes attention weights by scaling query-key dot products by the inverse square root of key dimension before applying softmax.",
      latex: "\\mathrm{Attention}(Q, K, V) = \\mathrm{softmax}\\left(\\frac{QK^T}{\\sqrt{d_k}}\\right)V",
      source_quote:
        "We compute the dot products of the query with all keys, divide each by sqrt(dk), and apply a softmax function.",
      page_number: 4,
      quote_verified: true,
    },
    {
      id: "multi_head_attention",
      label: "Multi-Head Attention",
      type: "methodology",
      summary:
        "Projects queries, keys, and values into multiple subspaces in parallel so the model attends to information from different representation positions.",
      latex: "\\mathrm{MultiHead}(Q,K,V) = \\mathrm{Concat}(\\mathrm{head}_1,\\dots,\\mathrm{head}_h)W^O",
      source_quote:
        "Multi-head attention allows the model to jointly attend to information from different representation subspaces.",
      page_number: 4,
      quote_verified: true,
    },
    {
      id: "wmt14_en_de",
      label: "WMT 2014 EN-DE",
      type: "dataset",
      summary:
        "Standard English-to-German machine translation benchmark containing approximately 4.5 million sentence pairs.",
      latex: null,
      source_quote:
        "We trained on the standard WMT 2014 English-German dataset consisting of about 4.5 million sentence pairs.",
      page_number: 7,
      quote_verified: true,
    },
    {
      id: "bleu_en_de",
      label: "28.4 BLEU Score",
      type: "metric",
      summary:
        "Transformer (big) achieves 28.4 BLEU on WMT 2014 English-to-German translation, outperforming prior single and ensemble models.",
      latex: null,
      source_quote:
        "On the WMT 2014 English-to-German translation task, the big transformer model outperforms the best previously reported models including ensembles by more than 2.0 BLEU.",
      page_number: 8,
      quote_verified: true,
    },
    {
      id: "bleu_en_fr",
      label: "41.8 BLEU EN-FR",
      type: "metric",
      summary:
        "Reaches 41.8 BLEU on English-to-French translation at a fraction of the training cost of competing architectures.",
      latex: null,
      source_quote: "Single model establishes a new state-of-the-art score of 41.8.",
      page_number: 8,
      quote_verified: false,
    },
    {
      id: "quadratic_complexity",
      label: "Quadratic Memory Cost",
      type: "limitation",
      summary:
        "Self-attention scales quadratically with sequence length, motivating restricted attention patterns for very long inputs like audio or video.",
      latex: "O(n^2 \\cdot d)",
      source_quote:
        "To improve computational performance for tasks involving very long sequences, self-attention could be restricted to considering only a neighborhood.",
      page_number: 9,
      quote_verified: true,
    },
  ],
  edges: [
    {
      source: "transformer_arch",
      target: "sequential_bottleneck",
      relation: "solves",
      label: "eliminates recurrence",
    },
    {
      source: "transformer_arch",
      target: "multi_head_attention",
      relation: "uses",
      label: "stacks layers",
    },
    {
      source: "multi_head_attention",
      target: "scaled_dot_product",
      relation: "uses",
      label: "runs in parallel",
    },
    {
      source: "transformer_arch",
      target: "wmt14_en_de",
      relation: "evaluated_on",
      label: "trained on",
    },
    {
      source: "wmt14_en_de",
      target: "bleu_en_de",
      relation: "evaluated_on",
      label: "measures score",
    },
    {
      source: "transformer_arch",
      target: "bleu_en_fr",
      relation: "outperforms",
      label: "sets SOTA",
    },
    {
      source: "scaled_dot_product",
      target: "quadratic_complexity",
      relation: "mitigates",
      label: "incurs O(n^2)",
    },
  ],
};
