# Related work

NeuroDB answers one question: when some payments have no confirmed order, what can a city's total be, and which receipt should be checked first? Most of its ingredients are established. This page says which ones, what each leaves open for this problem, and what the project adds.

## Summary

| Work | What it provides | What NeuroDB needs beyond it |
|---|---|---|
| Bounds over uncertain matches [1] | Lowest and highest SUM or COUNT over all valid matchings of two tables, found with bipartite matching | A suggestion of what to check next, and a rule for existing links that could be swapped |
| Range answers over unresolved or inconsistent data [2, 3] | A lowest and highest answer instead of one uncertain number | One payment per order, and a next check |
| Bounds with missing rows [4] | Hard bounds from constraints on rows that are absent | NeuroDB's payments are present. Their links are missing |
| Choosing what to clean [5, 6, 7] | A ranking of values or repairs to check, based on expected benefit | A guarantee that does not depend on probabilities |
| Record linkage [8, 9, 10] | The most likely links, optionally one-to-one | Every feasible link set, not only the best one |
| Payment reconciliation software [11] | Matched and unmatched items with exact sums | The effect of unmatched items on each reported total |
| Index recommendation [12, 13] | Candidate indexes judged by optimizer estimates | Measured reads, writes and storage on a copy |

This comparison is based on published descriptions. No head-to-head benchmark was run against these systems.

## Closest work: bounds over matchings

Turkcapar and Krishnan [1] compute the minimum and maximum of an aggregate over every valid one-to-many matching between two tables. They reduce SUM and COUNT to bipartite matching, which takes polynomial time. **NeuroDB's use of matching to bound a total is therefore not new.** With at most one payment per order, its bounds are close to a special case of their formulation.

The differences are in what surrounds the bound:

- **Next check.** Their intervals help an analyst compare matching rules. The paper does not recommend a record to verify. NeuroDB ranks receipts by how much each is guaranteed to narrow the interval.
- **Existing links.** They start from a set of candidate matches. NeuroDB starts from a report whose links are mostly present and asks whether those links could be exchanged. Payments in such a group have equal amounts, so an exchange inside the report cannot change a total. Only a group that crosses the report boundary and spans several cities can. Those cities are withheld.
- **Payment rules.** Time windows, exact retries and conflicting references are checked before bounds are computed.
- **Generality.** Their framework covers more queries, including AVG, and lets one base record take several matches. NeuroDB handles three fixed reports and one payment per order.

Range answers are older still. Arenas and colleagues [2] defined them for aggregates over databases that violate constraints. Sismanis and colleagues [3] applied ranges to grouped business reports when duplicate entities are unresolved. Predicate-constraints [4] give hard bounds when rows are missing altogether.

## Choosing what to check

Cleaning work is usually ranked by expected benefit. Cheng, Chen and Xie [5] choose which uncertain data to clean under a limited budget. Sintos, Agarwal and Yang [6] choose values that minimize expected variance, or that maximize the chance of overturning a claim. Guided Data Repair [7] ranks suggested repairs by value of information and learns from the user's answers.

The methods in [6] and [7] rely on probabilities. NeuroDB has no trustworthy probability for which order a payment belongs to, so it uses the worst feasible answer:

```text
guaranteed reduction = current width − largest width after any feasible answer
```

If no single receipt guarantees progress, it looks two checks ahead. If that also fails, it uses an average and labels it as not guaranteed. This is cautious. Where reliable probabilities exist, an expected-value method may need fewer checks.

## Linkage and reconciliation tools

Probabilistic linkage began with Fellegi and Sunter [8], and Splink [9] is a current open-source implementation. These tools score pairs of records. Moretti and colleagues [10] then select the one-to-one set with the highest total score. The output is one set of links. A second set that scores slightly lower but moves money to another city is not reported.

Reconciliation products track status. Stripe's bank reconciliation report [11] labels each payout as reconciled or unreconciled and gives exact sums for each group. Its documentation describes no range for a total and no ranking of items to review. It is also a mature product connected to live bank data. NeuroDB is a local prototype on synthetic and imported files.

NeuroDB can use a model to order candidates. The model cannot remove a feasible order or change a bound.

## Index experiments

Automatic index selection is long established. Chaudhuri and Narasayya [12] search for useful indexes for a workload, and HypoPG [13] lets PostgreSQL plan a query as if an index existed. QueryMind has a narrower aim. It builds one fixed index on an isolated copy and measures it, including slower writes and storage. It does not search for indexes.

## What the project adds

The contribution is a combination built for payment reports:

1. Exact city bounds that remain available on large reports.
2. A swap rule that withholds only the totals a swap could change.
3. A receipt suggestion backed by a worst-case guarantee over one or two checks.
4. Reviewed corrections saved as new versions, with every earlier report unchanged.
5. Models that can rank suggestions but never affect the bounds.

We found no paper or tool combining these in a web search in January 2027. That search was not systematic, so this is not a claim to be first.

## Limits of the comparison

- NeuroDB's bounds hold only if its matching rules hold. A payment captured 31 minutes after its order breaks them.
- Its policy results come from generated data that follows the same rules. See the [evaluation](evaluation.md#two-check-follow-up).
- Counting all matchings in a bipartite graph is #P-complete [14], so large cases report bounds without a scenario count. Finding the bounds uses the classical assignment problem [15].

## References

The note after each entry states what was read for this page.

1. D. Turkcapar and S. Krishnan. [Quantifying Uncertainty in Aggregate Queries over Integrated Datasets](https://arxiv.org/abs/2309.05178). arXiv:2309.05178, 2023. *Main sections.*
2. M. Arenas, L. Bertossi, J. Chomicki, X. He, V. Raghavan and J. Spinrad. [Scalar aggregation in inconsistent databases](https://researchconnect.buffalo.edu/en/publications/scalar-aggregation-in-inconsistent-databases/). Theoretical Computer Science 296(3):405–434, 2003. *Search summary.*
3. Y. Sismanis, L. Wang, A. Fuxman, P. J. Haas and B. Reinwald. [Resolution-Aware Query Answering for Business Intelligence](https://people.cs.umass.edu/~phaas/files/RAQApjh.pdf). ICDE 2009, 976–987. *Authors' slides.*
4. X. Liang, Z. Shang, S. Krishnan, A. J. Elmore and M. J. Franklin. [Fast and Reliable Missing Data Contingency Analysis with Predicate-Constraints](https://arxiv.org/abs/2004.04139). SIGMOD 2020. *Abstract and selected passages.*
5. R. Cheng, J. Chen and X. Xie. [Cleaning Uncertain Data with Quality Guarantees](https://doi.org/10.14778/1454159.1454164). PVLDB 1(1), 2008. *Search summary.*
6. S. Sintos, P. K. Agarwal and J. Yang. [Selecting Data to Clean for Fact Checking: Minimizing Uncertainty vs. Maximizing Surprise](https://arxiv.org/abs/1909.05380). PVLDB 12(13):2408–2421, 2019. *Abstract and selected passages.*
7. M. Yakout, A. K. Elmagarmid, J. Neville, M. Ouzzani and I. F. Ilyas. [Guided Data Repair](https://arxiv.org/abs/1103.3103). PVLDB 4(5):279–289, 2011. *Abstract and selected passages.*
8. I. P. Fellegi and A. B. Sunter. [A Theory for Record Linkage](https://cs.cornell.edu/~shmat/courses/cs6434/fellegi-sunter.pdf). Journal of the American Statistical Association, 1969. *Citation only.*
9. UK Ministry of Justice. [Splink](https://www.gov.uk/government/publications/joined-up-data-in-government-the-future-of-data-linking-methods/splink-mojs-open-source-library-for-probabilistic-record-linkage-at-scale). *Full page, updated July 2021.*
10. D. Moretti, L. Valentino and T. Tuoto. [Optimization Routines for Enforcing One-to-One Matches in Record Linkage Problems](https://journal.r-project.org/articles/RJ-2019-008/). The R Journal 11(1):185–197, 2019. *Full text.*
11. Stripe. [Bank reconciliation](https://docs.stripe.com/reconciliation/bank-reconciliation). Accessed January 2027. *Full page.*
12. S. Chaudhuri and V. Narasayya. [An Efficient, Cost-Driven Index Selection Tool for Microsoft SQL Server](https://www.vldb.org/conf/1997/P146.PDF). VLDB 1997. *Search summary.*
13. [HypoPG](https://github.com/HypoPG/hypopg), hypothetical indexes for PostgreSQL. *Package description.*
14. L. G. Valiant. [The complexity of computing the permanent](https://sites.math.washington.edu/~billey/colombia/references/valiant.permanent.1979pdf.pdf). Theoretical Computer Science 8:189–201, 1979. *Search summary.*
15. H. W. Kuhn. [The Hungarian method for the assignment problem](https://doi.org/10.1002/nav.3800020109). Naval Research Logistics Quarterly 2(1–2):83–97, 1955. *Search summary.*
