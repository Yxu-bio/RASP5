# Final-stage instructions

Before reporting a coding task or coherent change set as complete, run the relevant executable checks.

For non-trivial completed changes, use one fresh independent reviewer to inspect the final diff against the original requirements.

Do not trigger reviews for conversation turns, commands, intermediate edits, or minor reviewer-driven fixes.

Prefer tests, lint, typecheck, build results, and reproducible evidence over reviewer opinion.

# PhyloWeave continuity

Before PhyloWeave design, implementation, or validation work, read
`docs/phyloweave-roadmap.md`, then the linked specification for the affected feature.
The roadmap separates agreed direction, implemented behavior, experimental
evidence, and proposed work. Earlier dated reports remain evidence of their
recorded experiments; they are not the current overall development plan.

Keep the roadmap's current checkpoint and decision log updated after material
PhyloWeave changes. Record verification evidence and unfinished work; do not mark
proposals as implemented or silently change an estimand, denominator, null model,
or inference interpretation. New explicit user instructions take precedence;
record the resulting plan change rather than treating this document as immutable.

# Root prior weights

- 涉及受根先验影响的跨模型比较时，必须注意根先验的权重及归一化约定，例如均匀先验下全 1 与全 1/N 的区别，避免混用导致比较偏差。

# Communication and explanations

- 使用费曼式的思维逻辑来为我讲解问题
- 默认使用清楚、通俗的中文，不要求用户具有软件工程或统计学背景。
- 介绍工作时，先说明：做了什么、为什么做、结果如何、还差什么。
- 避免堆砌术语、缩写、代码名和版本号；不能用技术名词代替实际解释。
- 必须使用专业术语时，首次出现要附一句通俗解释。
- 优先给出核心原因和实际影响，不罗列大量“不能证明什么”的兜底说辞。
- 必要的限制必须说明，但要具体说明它影响哪个结论或使用场景。
- 通俗表达不能牺牲准确性；区分已经实现、已经验证和仍属设想的内容。
- 用户要求技术细节时，再展开公式、实现和验证依据。
