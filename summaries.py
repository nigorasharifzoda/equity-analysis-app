# This file writes the Analyst Summaries with simple rules (no AI).
from calculations import RATIOS, as_number, as_percent, compare_ratio

# The summaries are written by "if" rules that compare a ratio with a threshold.
# The thresholds are common rules of thumb, not laws. What is normal depends on
# the industry: supermarkets have low margins and software companies high ones.
# You can change the numbers here, and both summaries will use the new ones.

# Revenue growth: above 10% = strong, 3% to 10% = moderate, 0% to 3% = slow.
# Below 0% means that revenue fell.
GROWTH_STRONG = 0.10
GROWTH_MODERATE = 0.03
# A change smaller than 0.5% (up or down) is called "almost unchanged".
GROWTH_FLAT = 0.005

# Gross margin: above 50% = high, 25% to 50% = medium, below 25% = low.
GROSS_MARGIN_HIGH = 0.50
GROSS_MARGIN_MEDIUM = 0.25

# Net profit margin: above 20% = high, 8% to 20% = solid, 0% to 8% = low.
# Below 0% means that the company made a loss.
NET_MARGIN_HIGH = 0.20
NET_MARGIN_SOLID = 0.08

# ROE: above 15% = high, 8% to 15% = moderate, below 8% = low.
ROE_HIGH = 0.15
ROE_MODERATE = 0.08
# ROE ÷ ROA tells us how many times bigger assets are than equity.
# Above 3, equity is less than a third of assets. Most of the company is then
# paid for with other people's money, and that makes ROE look much better.
ROE_TO_ROA_LARGE = 3

# ROA: above 10% = high, 4% to 10% = moderate, below 4% = low.
ROA_HIGH = 0.10
ROA_MODERATE = 0.04

# Debt-to-equity: above 1.5 = high, 0.5 to 1.5 = moderate, below 0.5 = low.
# 1.5 means: 1.50 of debt for every 1.00 that belongs to the shareholders.
DEBT_HIGH = 1.5
DEBT_MODERATE = 0.5

# Current ratio: below 1 = tight, because the bills due within a year are bigger
# than the assets that can become cash within a year. 1 to 1.5 = adequate,
# 1.5 to 3 = comfortable, above 3 = very high (maybe too much unused cash).
LIQUIDITY_TIGHT = 1.0
LIQUIDITY_COMFORTABLE = 1.5
LIQUIDITY_VERY_HIGH = 3.0

# We need at least this many topics, otherwise a summary would say very little.
MIN_TOPICS = 3


def level(value, high, medium, words):
    """Choose a word. words = (above high, between the two, below medium)."""
    if value > high:
        return words[0]
    if value >= medium:
        return words[1]
    return words[2]


def join_words(words):
    """Turn ['A', 'B', 'C'] into 'A, B and C'."""
    if len(words) < 2:
        return "".join(words)
    return ", ".join(words[:-1]) + " and " + words[-1]


def finish_summary(topics):
    """Keep the topics that have a sentence and name the missing ones.

    topics looks like {"revenue growth": "Revenue grew...", "debt": None}.
    Returns a list of 4 to 6 sentences, or an empty list if too much is missing.
    """
    sentences = [text for text in topics.values() if text]
    missing = [topic for topic, text in topics.items() if not text]
    if len(sentences) < MIN_TOPICS:
        return []
    if missing:
        sentences.append(
            f"There is not enough data to judge {join_words(missing)}."
        )
    return sentences


def describe_growth(growth):
    if growth is None:
        return None
    if abs(growth) < GROWTH_FLAT:
        return "Revenue was almost unchanged compared with the year before."
    if growth < 0:
        return f"Revenue fell by {as_percent(-growth)} compared with the year before."
    word = level(growth, GROWTH_STRONG, GROWTH_MODERATE, ("strong", "moderate", "slow"))
    return f"Revenue grew by {as_percent(growth)} in the latest year, which is {word} growth."


def describe_gross_margin(margin):
    if margin is None:
        return None
    if margin < 0:
        return (
            f"The gross margin is negative ({as_percent(margin)}), so making the "
            "products or services cost more than their sales brought in."
        )
    word = level(margin, GROSS_MARGIN_HIGH, GROSS_MARGIN_MEDIUM, ("high", "medium", "low"))
    return (
        f"The gross margin is {word} at {as_percent(margin)}, which is the share of "
        "revenue left after the direct costs of what was sold."
    )


def describe_net_margin(margin, currency):
    if margin is None:
        return None
    if margin < 0:
        return f"The company made a loss, with a net profit margin of {as_percent(margin)}."
    word = level(margin, NET_MARGIN_HIGH, NET_MARGIN_SOLID, ("high", "solid", "low"))
    return (
        f"The net profit margin is {word} at {as_percent(margin)}, so about "
        f"{margin * 100:.1f} of every 100 {currency or 'units'} of revenue became profit."
    )


def describe_returns(roe, roa):
    if roe is None and roa is None:
        return None
    if roe is None:
        word = level(roa, ROA_HIGH, ROA_MODERATE, ("high", "moderate", "low"))
        if roa < 0:
            word = "negative"
        return f"Return on assets is {word} at {as_percent(roa)}."
    if roe < 0:
        return f"Return on equity is negative at {as_percent(roe)} because of the loss."

    word = level(roe, ROE_HIGH, ROE_MODERATE, ("high", "moderate", "low"))
    text = f"Return on equity is {word} at {as_percent(roe)}"
    if roa is None:
        return text + "."
    if roa > 0 and roe / roa > ROE_TO_ROA_LARGE:
        return (
            f"{text}, but this is lifted by equity that is small compared with "
            f"total assets, and return on assets is {as_percent(roa)}."
        )
    return f"{text}, and return on assets is {as_percent(roa)}."


def describe_debt(debt, equity):
    # Negative equity is an important warning, so it gets its own sentence.
    if equity is not None and equity < 0:
        return (
            "Shareholders' equity is negative, meaning the company owes more than "
            "its assets are worth in the books, so its debt needs a closer look."
        )
    if debt is None:
        return None
    word = level(debt, DEBT_HIGH, DEBT_MODERATE, ("high", "moderate", "low"))
    return f"Debt looks {word} compared with equity, with a debt-to-equity ratio of {as_number(debt)}."


def describe_liquidity(current):
    if current is None:
        return None
    text = f"Liquidity looks {{}}, with a current ratio of {as_number(current)}"
    if current < LIQUIDITY_TIGHT:
        return text.format("tight") + (
            ", because the bills due within a year are bigger than the current assets."
        )
    if current < LIQUIDITY_COMFORTABLE:
        return text.format("adequate") + (
            ", so current assets cover the bills due within a year without a big buffer."
        )
    if current <= LIQUIDITY_VERY_HIGH:
        return text.format("comfortable") + "."
    return text.format("very comfortable") + (
        ", although such a high number can also mean that cash is not being used."
    )


def summarize_company(ratios, figures, currency):
    """Write the summary for one company."""
    return finish_summary({
        "revenue growth": describe_growth(ratios["Revenue growth"]),
        "gross margin": describe_gross_margin(ratios["Gross margin"]),
        "net profit margin": describe_net_margin(ratios["Net profit margin"], currency),
        "returns": describe_returns(
            ratios["ROE (return on equity)"], ratios["ROA (return on assets)"]
        ),
        "debt": describe_debt(ratios["Debt-to-equity"], figures["Shareholders' equity"]),
        "liquidity": describe_liquidity(ratios["Current ratio"]),
    })


def rank_peers(name, peers):
    """Compare the companies on one ratio, with texts ready for a sentence.

    Returns None if fewer than two companies have a number.
    """
    result = compare_ratio(name, peers)
    values, best, worst = result["values"], result["best"], result["worst"]
    if len(values) < 2:
        return None
    show = RATIOS[name]["format"]
    if not best:
        # All numbers are the same, so nobody is best or worst.
        return {"equal_text": show(next(iter(values.values())))}
    return {
        "equal_text": None,
        "values": values,
        "best": join_words(best),
        "best_value": values[best[0]],
        "best_text": f"{join_words(best)} ({show(values[best[0]])})",
        "worst_text": f"{join_words(worst)} ({show(values[worst[0]])})",
    }


def compare_growth(peers):
    rank = rank_peers("Revenue growth", peers)
    if not rank:
        return None
    if rank["equal_text"]:
        return f"All companies with data had the same revenue growth, {rank['equal_text']}."
    if rank["best_value"] < 0:
        return (
            f"Revenue fell at every company with data, the least at "
            f"{rank['best_text']} and the most at {rank['worst_text']}."
        )
    word = level(
        rank["best_value"], GROWTH_STRONG, GROWTH_MODERATE, ("strong", "moderate", "slow")
    )
    return (
        f"{rank['best_text']} had the fastest revenue growth, which is {word}, "
        f"while {rank['worst_text']} was at the bottom."
    )


def compare_net_margin(peers):
    rank = rank_peers("Net profit margin", peers)
    if not rank:
        return None
    if rank["equal_text"]:
        return f"All companies with data had the same net profit margin, {rank['equal_text']}."
    if rank["best_value"] < 0:
        return (
            f"Every company with data made a loss, and {rank['best_text']} had "
            "the smallest loss compared with its revenue."
        )
    word = level(
        rank["best_value"], NET_MARGIN_HIGH, NET_MARGIN_SOLID, ("high", "solid", "low")
    )
    text = (
        f"Measured by net profit margin, {rank['best_text']} was the most "
        f"profitable, which is a {word} margin, and {rank['worst_text']} the least"
    )
    losses = [t for t, v in rank["values"].items() if v < 0]
    if losses:
        text += f", with a loss at {join_words(losses)}"
    return text + "."


def compare_returns(peers):
    # We start with ROA, because a small equity can't make it look better.
    roa = rank_peers("ROA (return on assets)", peers)
    if not roa:
        return None
    if roa["equal_text"]:
        return f"All companies with data had the same return on assets, {roa['equal_text']}."
    if roa["best_value"] < 0:
        return (
            f"Return on assets was negative at every company with data, the least "
            f"bad at {roa['best_text']} and the worst at {roa['worst_text']}."
        )
    text = f"{roa['best_text']} earned the highest return on its assets"
    roe = rank_peers("ROE (return on equity)", peers)
    if not roe or roe["equal_text"]:
        return text + "."
    if roe["best"] == roa["best"]:
        return text + f" and also had the highest return on equity, {as_percent(roe['best_value'])}."
    return text + f", but {roe['best_text']} had the highest return on equity."


def compare_debt(peers):
    # Companies with negative equity have no debt-to-equity ratio,
    # so we name them separately. Otherwise they would look harmless.
    negative = [
        t for t, peer in peers.items()
        if (peer["figures"]["Shareholders' equity"] or 0) < 0
    ]
    rank = rank_peers("Debt-to-equity", peers)
    if not rank:
        if negative:
            return f"Debt can't be ranked, but equity is negative at {join_words(negative)}, which is a warning sign."
        return None
    if rank["equal_text"]:
        text = f"All companies with data had the same debt-to-equity ratio, {rank['equal_text']}"
        if negative:
            text += f", but equity is negative at {join_words(negative)}, which is a warning sign"
        return text + "."
    text = (
        f"{rank['worst_text']} had the most debt compared with equity and "
        f"{rank['best_text']} the least"
    )
    high = [t for t, v in rank["values"].items() if v > DEBT_HIGH]
    if high:
        text += f", with a high level (above {DEBT_HIGH}) at {join_words(high)}"
    else:
        text += f", and no ratio was high (above {DEBT_HIGH})"
    if negative:
        text += f", but {join_words(negative)} could not be ranked because of negative equity"
    return text + "."


def compare_liquidity(peers):
    rank = rank_peers("Current ratio", peers)
    if not rank:
        return None
    if rank["equal_text"]:
        return f"All companies with data had the same current ratio, {rank['equal_text']}."
    text = f"{rank['best_text']} had the highest current ratio"
    tight = [t for t, v in rank["values"].items() if v < LIQUIDITY_TIGHT]
    if tight:
        return text + f", while liquidity looked tight (below 1) at {join_words(tight)}."
    return text + ", and no company with data was below 1, where liquidity starts to look tight."


def compare_overall(peers):
    """Count how often each company is the best."""
    wins = dict.fromkeys(peers, 0)
    for name in RATIOS:
        for ticker in compare_ratio(name, peers)["best"]:
            wins[ticker] += 1
    most = max(wins.values())
    if most == 0:
        return None
    leaders = [t for t, count in wins.items() if count == most]
    text = (
        f"Overall, {join_words(leaders)} came first most often, "
        f"in {most} of the {len(RATIOS)} ratios"
    )
    if len(leaders) > 1:
        return text + " each, so there is no single leader."
    return text + ", but that alone does not make it the best investment."


def summarize_peers(peers):
    """Write the summary that compares the companies."""
    return finish_summary({
        "revenue growth": compare_growth(peers),
        "profitability": compare_net_margin(peers),
        "returns": compare_returns(peers),
        "debt": compare_debt(peers),
        "liquidity": compare_liquidity(peers),
        "the overall ranking": compare_overall(peers),
    })
