---
title: Evaluating Genomic Language Models for Generative Design
description: How to read genomic language model benchmarks, compare reinforcement learning with other post-training methods, and spot data leakage.
date: 2026-12-11
tags: [Genomic language models, Reinforcement learning, Evaluation]
references:
  - title: Effects of Structural Reward Shaping on Biophysical Properties in RL-Trained Plasmid Generators
    url: https://proceedings.mlr.press/v306/thiel26a.html
  - title: "PlasmidLM: A Promptable DNA Language Model via Verifiable-Reward Post-Training"
    url: https://doi.org/10.64898/2026.05.19.725242
  - title: Quantifying Memorization and Privacy Risks in Genomic Language Models
    url: https://arxiv.org/abs/2603.08913
---

A genomic language model can score well at predicting the next token and still be hard to judge as a design tool. For generative genomic design, a benchmark needs to say what the model was asked to do, how similar the test examples were to its training data, and what evidence supports the result. A single score rarely answers all three questions.

## Match the metric to the claim

Perplexity measures how well a model predicts observed sequences. A conditional generation benchmark asks whether the model follows the request. A distributional comparison asks whether a set of outputs resembles a reference set on measured properties. Each supports a different claim. A benchmark can report all three and get different rankings, as we saw when comparing supervised fine-tuning and reinforcement learning in [our ICML study](https://proceedings.mlr.press/v306/thiel26a.html).

## Check for related examples across the split

Different record IDs can refer to nearly identical sequences. A random split can therefore put close relatives on either side of the train–test boundary. For a claim about generalization to unfamiliar examples, look for a split based on relevant similarity and a clear account of what was excluded. Check pretraining and post-training exposure separately. When the pretraining corpus is unavailable, the paper can still document which comparisons it was able to make.

## Compare post-training at the same sampling budget

A single-sample score and a best-of-several score answer different questions. A fair comparison states how many candidates each model produces and how the evaluator selects among them. It also explains how the evaluation relates to the reward used during reinforcement learning. If the same signal serves as both reward and score, an independent measurement can help show how far the gains transfer.

## Keep computational and experimental evidence separate

State what the reported result measured. A computational check supports a claim about that check. Agreement with an independent measurement adds evidence, and a physical experiment addresses what happened under its reported conditions. Version the benchmark and report enough context for a reader to compare results across papers. For a concrete example of evaluating prompt adherence separately from other criteria, see the [PlasmidLM preprint](https://doi.org/10.64898/2026.05.19.725242).
