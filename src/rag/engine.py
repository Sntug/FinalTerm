import re
import time

from src.slm.client import load_config as load_slm_config

from . import data, router

SCOPE = ("Hệ thống chỉ trả lời về xu hướng chủ đề, nhóm đồng tác giả, tổ chức và quốc gia trên mẫu bài "
         "CVPR 2024–2026 và ICCV 2023, 2025.")
LABELS_EN = {"chưa đủ bằng chứng": "insufficient evidence", "chỉ mô tả": "descriptive only",
             "tăng có bằng chứng": "increase with evidence", "giảm có bằng chứng": "decrease with evidence",
             "khác biệt mô tả giữa hội nghị": "descriptive difference between conferences"}
ID_PREFIX = r"cvf:|author:|institution:|task:|method:|dataset:|paper:|\b[LCS]\d{3}\b"
EXPLAIN = """{instruction}
Write plain prose, no lists, no IDs. Mention only the first item of DATA and, if present, its evidence label word for word.
Only use numbers and names that appear in DATA. Do not guess causes, do not forecast.
DATA:
{facts}
ANSWER:"""


class Facts:
    def __init__(self):
        self.ids, self.names, self.numbers, self.ratios, self.label = set(), set(), set(), set(), ""

    def id(self, *values):
        self.ids |= {str(value) for value in values}

    def name(self, *values):
        self.names |= {str(value) for value in values if str(value)}

    def number(self, *values):
        self.numbers |= {round(abs(float(value)), 2) for value in values}

    def ratio(self, part, whole):
        self.ratios.add((int(part), int(whole)))
        self.number(part, whole)

    def edition(self, *editions):
        for edition in editions:
            self.name(edition, f"{edition[:-4]} {edition[-4:]}")
            self.number(edition[-4:])


def verify(text, facts):
    for known in sorted(facts.ids, key=len, reverse=True):
        text = re.sub(rf"(?<![\w:-]){re.escape(known)}(?![\w:-])", " ", text)
    problems = [f"ID không có trong dữ liệu: {match.group(0)}…"
                for match in re.finditer(rf"(?:{ID_PREFIX})[\w:-]*", text)]
    text = re.sub(rf"(?:{ID_PREFIX})[\w:-]*", " ", text)
    for known in sorted(facts.names, key=len, reverse=True):
        text = re.sub(re.escape(known), " ", text, flags=re.IGNORECASE)
    text = re.sub(r"(?<=\d),(?=\d)", ".", re.sub(r"\b[234]D\b", " ", text))
    problems += [f"tỷ số không có trong dữ liệu: {a}/{b}" for a, b in re.findall(r"(\d+)\s*/\s*(\d+)", text)
                 if (int(a), int(b)) not in facts.ratios]
    problems += [f"số không có trong dữ liệu: {value}" for value in re.findall(r"\d+(?:\.\d+)?", text)
                 if round(float(value), 2) not in facts.numbers]
    return problems


class Turn:
    def __init__(self, question, parsed, context, store):
        self.question, self.parsed, self.context, self.store = question, parsed, context, store
        self.config = store.config
        self.facts, self.notes, self.lines, self.papers = Facts(), [], [], {}
        self.graph, self.updates, self.answered = {}, {}, False

    def say(self, vi, en):
        self.lines.append(en if self.parsed["lang"] == "en" else vi)

    def label(self, value):
        return LABELS_EN.get(value, value) if self.parsed["lang"] == "en" else value

    def topic_ref(self, row):
        self.facts.id(row.topic_id)
        self.facts.name(row.topic_name)
        return f"{row.topic_name} ({row.topic_id})"

    def node(self, node_id, label, name, **extra):
        self.graph[node_id] = {"id": node_id, "label": label, "name": name, **extra}

    def edge(self, source, target, kind):
        self.graph[(source, target, kind)] = {"source": source, "target": target, "type": kind}

    def note_tie(self, values, shown):
        if shown > 0 and len(values) > shown and values[shown - 1] == values[shown]:
            n_tied = sum(1 for value in values if value == values[shown - 1])
            self.notes.append(f"Có {n_tied} mục hòa ở mức cuối top {shown} (xếp theo mã ID).")

    def cite(self, papers):
        shown = []
        for paper in papers[:self.config["paper_limit"]]:
            paper_id = paper["paper_id"] if isinstance(paper, dict) else paper
            self.facts.id(paper_id)
            self.papers.setdefault(paper_id, paper if isinstance(paper, dict) else {"paper_id": paper_id})
            shown.append(paper_id)
        self.facts.number(len(papers), len(shown))
        text = ", ".join(shown)
        if len(papers) > len(shown):
            text += f" (+{len(papers) - len(shown)})"
            self.facts.number(len(papers) - len(shown))
        return text

    def topic(self):
        found = self.parsed["topic_ids"]
        lexicon = self.store.lexicon()["topics"]
        if len(found) > 1:
            options = "; ".join(f"{lexicon[t]['name']} ({t})" for t in found)
            raise data.Missing(f"câu hỏi nhắc nhiều chủ đề, hãy chọn một: {options}")
        topic_id = found[0] if found else self.context.get("topic_id") if self.parsed["refers"] else None
        if topic_id is None:
            raise data.Missing("chưa rõ chủ đề nào; hãy nêu tên chủ đề hoặc hỏi về xu hướng trước")
        name = lexicon.get(topic_id, {}).get("name", topic_id)
        self.facts.id(topic_id)
        self.facts.name(name)
        return topic_id, name

    def conference(self):
        return self.parsed["conference"] or self.context.get("conference") or self.config["default_conference"]

    def pair(self, conference):
        table = self.store.table("comparability")
        table = table[table.conference == conference]
        years = self.parsed["years"]
        if years:
            table = table[table.edition_to == f"{conference}{years[-1]}"]
            if len(years) > 1:
                table = table[table.edition_from == f"{conference}{years[0]}"]
        if table.empty:
            raise data.Missing(f"không có cặp kỳ so sánh {conference} {' '.join(map(str, years))} trong dữ liệu")
        best = table[table.passed] if table.passed.any() else table
        row = best.sort_values(["edition_to", "edition_from"], ascending=False).iloc[0]
        return row.edition_from, row.edition_to, bool(row.passed), row.reason

    def edition(self):
        conference, years = self.conference(), self.parsed["years"]
        if years:
            return f"{conference}{years[-1]}"
        if self.context.get("edition_to") and self.context.get("conference") == conference:
            return self.context["edition_to"]
        return self.pair(conference)[1]

    def topic_papers(self, topic_id, edition, author_ids=None):
        rows = self.store.query("rag_topic_papers", topic_id=topic_id, venue_edition=edition, author_ids=author_ids)
        if author_ids is not None:
            rows = [row for row in rows if row.get("authors")]
        for row in rows[:self.config["paper_limit"]]:
            self.node(row["paper_id"], "Paper", row.get("title") or row["paper_id"], cvf_url=row.get("cvf_url"))
            self.node(topic_id, row.get("topic_type") or "Method", row.get("topic_name") or topic_id)
            self.edge(row["paper_id"], topic_id, row.get("relation") or "STUDIES")
            for author in row.get("authors", [])[:3]:
                self.node(author["id"], "Author", author["name"])
                self.edge(author["id"], row["paper_id"], "AUTHORED")
        return rows

    def source_line(self, row, edition, count):
        try:
            rows = self.topic_papers(row.topic_id, edition)
        except data.Missing as error:
            self.notes.append(f"Chưa liệt kê được bài nguồn: {error}")
            return
        if len(rows) != int(count):
            self.notes.append(f"Đối soát lệch: bảng ghi {int(count)} bài, đồ thị có {len(rows)} bài cho "
                              f"{row.topic_id} ở {edition}.")
        if rows:
            listed = self.cite(rows)
            self.say(f"Bài nguồn của {row.topic_name} ở {edition}: {listed}",
                     f"Source papers for {row.topic_name} at {edition}: {listed}")

    def trend(self):
        conference, kind = self.conference(), self.parsed["direction"] or "change"
        top_k = self.config["top_k"]
        self.updates.update(conference=conference, direction=kind, community_id=None)
        if kind == "gap":
            return self.venue_gap(top_k)
        if kind == "popular":
            return self.popular(conference, top_k)
        start, end, passed, reason = self.pair(conference)
        self.facts.edition(start, end)
        self.updates.update(edition_from=start, edition_to=end, venue_edition=end)
        table = self.store.table("emerging" if kind == "emerging" else "topic_change")
        table = table[(table.conference == conference) & (table.edition_from == start) & (table.edition_to == end)]
        gate_vi = "qua cổng so sánh" if passed else f"chỉ mô tả: {reason}"
        gate_en = "passes the comparability gate" if passed else f"descriptive only: {reason}"
        self.facts.name(reason)
        self.say(f"Cặp {start} → {end} ({gate_vi}).", f"Pair {start} → {end} ({gate_en}).")
        if self.parsed["topic_type"]:
            table = table[table.topic_type == self.parsed["topic_type"]]
        if self.parsed["topic_ids"]:
            table = table[table.topic_id.isin(self.parsed["topic_ids"])]
        if kind == "emerging":
            table = table[table.is_candidate]
            if not passed or table.empty:
                self.say("Chưa thấy ứng viên mới nổi nào được xác nhận cho cặp này.",
                         "No confirmed emerging candidate for this pair.")
                self.answered = True
                return
            table = table.sort_values(["x_to", "topic_id"], ascending=[False, True])
        else:
            table = table.dropna(subset=["delta_pp"])
            if table.empty:
                raise data.Missing("bảng thay đổi không có chủ đề này cho cặp kỳ đang xét")
            if self.parsed["topic_ids"]:
                kind = "change"
            if kind in ("up", "down"):
                table = table[table.delta_pp > 0] if kind == "up" else table[table.delta_pp < 0]
            order = table.delta_pp if kind == "up" else -table.delta_pp if kind == "down" else table.delta_pp.abs()
            table = table.assign(order=order).sort_values(["order", "x_to", "topic_id"],
                                                          ascending=[False, False, True])
            if table.empty:
                self.say("Không có chủ đề nào thay đổi theo hướng này trong bảng.",
                         "No topic changes in this direction in the table.")
                self.answered = True
                return
        rows = list(table.head(top_k).itertuples())
        self.note_tie(table["x_to"].tolist() if kind == "emerging" else table["order"].tolist(), len(rows))
        for row in rows:
            self.facts.ratio(row.x_from, row.n_from)
            self.facts.ratio(row.x_to, row.n_to)
            counts = f"{row.x_from}/{row.n_from} → {row.x_to}/{row.n_to}"
            ref = self.topic_ref(row)
            if kind == "emerging":
                self.say(f"- {ref}: {counts} bài, ứng viên mới nổi", f"- {ref}: {counts} papers, emerging candidate")
                continue
            self.facts.number(row.delta_pp)
            label = row.label if passed else "chỉ mô tả"
            self.facts.label = self.facts.label or self.label(label)
            self.say(f"- {ref}: {counts} bài, Δ {row.delta_pp:+.2f} điểm phần trăm, nhãn: {label}",
                     f"- {ref}: {counts} papers, Δ {row.delta_pp:+.2f} percentage points, label: {self.label(label)}")
        self.answered = True
        self.updates.update(topic_id=rows[0].topic_id)
        self.source_line(rows[0], end, rows[0].x_to)

    def popular(self, conference, top_k):
        years = self.parsed["years"]
        edition = f"{conference}{years[-1]}" if years else self.pair(conference)[1]
        table = self.store.table("topic_share")
        table = table[table.venue_edition == edition].dropna(subset=["share"])
        if self.parsed["topic_type"]:
            table = table[table.topic_type == self.parsed["topic_type"]]
        if self.parsed["topic_ids"]:
            table = table[table.topic_id.isin(self.parsed["topic_ids"])]
        if table.empty:
            raise data.Missing(f"bảng tỷ trọng không có dữ liệu cho {edition}")
        self.facts.edition(edition)
        self.updates.update(edition_to=edition, venue_edition=edition)
        self.say(f"Chủ đề phổ biến ở {edition}:", f"Most common topics at {edition}:")
        ordered = table.sort_values(["share", "topic_id"], ascending=[False, True])
        rows = list(ordered.head(top_k).itertuples())
        self.note_tie(ordered["share"].tolist(), len(rows))
        for row in rows:
            self.facts.ratio(row.x, row.n)
            self.facts.number(100 * row.share)
            ref = self.topic_ref(row)
            self.say(f"- {ref}: {row.x}/{row.n} bài ({100 * row.share:.2f}%)",
                     f"- {ref}: {row.x}/{row.n} papers ({100 * row.share:.2f}%)")
        self.answered = True
        self.updates.update(topic_id=rows[0].topic_id)
        self.source_line(rows[0], edition, rows[0].x)

    def venue_gap(self, top_k):
        table = self.store.table("venue_gap_2025").dropna(subset=["gap_pp"])
        if self.parsed["topic_type"]:
            table = table[table.topic_type == self.parsed["topic_type"]]
        if self.parsed["topic_ids"]:
            table = table[table.topic_id.isin(self.parsed["topic_ids"])]
        if table.empty:
            raise data.Missing("bảng khác biệt hội nghị 2025 không có chủ đề này")
        self.facts.edition("CVPR2025", "ICCV2025")
        self.say("CVPR2025 so với ICCV2025 (quan sát cùng năm, không phải xu hướng):",
                 "CVPR2025 versus ICCV2025 (same-year observation, not a trend):")
        order = table.assign(order=table.gap_pp.abs()).sort_values(["order", "topic_id"], ascending=[False, True])
        rows = list(order.head(top_k).itertuples())
        self.note_tie(order["order"].tolist(), len(rows))
        for row in rows:
            self.facts.ratio(row.x_cvpr, row.n_cvpr)
            self.facts.ratio(row.x_iccv, row.n_iccv)
            self.facts.number(row.gap_pp)
            ref = self.topic_ref(row)
            pair = f"CVPR2025 {row.x_cvpr}/{row.n_cvpr}, ICCV2025 {row.x_iccv}/{row.n_iccv}"
            self.say(f"- {ref}: {pair}, chênh {row.gap_pp:+.2f} điểm phần trăm, nhãn: {row.label}",
                     f"- {ref}: {pair}, gap {row.gap_pp:+.2f} percentage points, label: {self.label(row.label)}")
        self.answered = True
        self.updates.update(topic_id=rows[0].topic_id, venue_edition="CVPR2025", edition_to="CVPR2025")

    def core_of(self, community_id, edition):
        ranking = self.store.table("group_ranking")
        match = ranking[(ranking.community_id == community_id) & (ranking.venue_edition == edition)]
        cores = self.store.table("kcore")
        if match.empty:
            match = cores[(cores.community_id == community_id) & (cores.is_community_core == 1)]
            core_id = match.author_id.iloc[0] if not match.empty else None
        else:
            core_id = match.core_author_id.iloc[0]
        names = cores[cores.author_id == core_id]
        name = names["name"].iloc[0] if not names.empty else core_id
        if core_id is None:
            return None, ""
        self.facts.id(core_id)
        self.facts.name(name)
        return core_id, f"{name}, {core_id}"

    def groups_for_topic(self):
        topic_id, name = self.topic()
        edition = self.edition()
        leaders = self.store.table("topic_leaders")
        leaders = leaders[(leaders.venue_edition == edition) & (leaders.topic_id == topic_id)]
        leaders = leaders.dropna(subset=["community_id"])
        if leaders.empty:
            raise data.Missing(f"bảng nhóm chưa có nhóm nào cho {name} ở {edition}")
        members = self.store.table("communities")
        self.facts.edition(edition)
        self.say(f"Nhóm đang làm {name} ({topic_id}) ở {edition}:",
                 f"Groups working on {name} ({topic_id}) at {edition}:")
        if "n_papers" in leaders.columns:
            leaders = leaders.sort_values("n_papers", ascending=False, kind="stable")
            rows = leaders.head(self.config["top_k"]).to_dict("records")
            self.note_tie(leaders["n_papers"].tolist(), len(rows))
        else:
            rows = leaders.head(self.config["top_k"]).to_dict("records")
        for row in rows:
            group, count, total = row["community_id"], row.get("n_papers"), row.get("n_group_papers")
            authors = sorted(members[members.community_id == group].author_id)
            core_id, core = self.core_of(group, edition)
            self.facts.id(group)
            papers = []
            try:
                topics = self.store.query("trend_q1b", author_ids=authors, core_author_id=core_id,
                                          venue_edition=edition, limit=1000)
                papers = [p for t in topics if t["topic_id"] == topic_id for p in t["source_papers"]]
                if count is not None and len(papers) != count:
                    self.notes.append(f"Đối soát lệch: bảng ghi {int(count)} bài, Q1b trả {len(papers)} bài cho "
                                      f"nhóm {group}.")
                count = len(papers) if count is None else count
                total = topics[0]["n_group_text_papers"] if total is None and topics else total
                self.topic_papers(topic_id, edition, authors)
            except data.Missing as error:
                self.notes.append(f"Chưa liệt kê được bài nguồn của nhóm {group}: {error}")
            listed = self.cite(papers) if papers else ""
            share_vi, share_en = "chưa đếm được số bài", "paper count unavailable"
            if count is not None and total is not None:
                self.facts.ratio(count, total)
                share_vi = f"{int(count)}/{int(total)} bài của nhóm có chủ đề này"
                share_en = f"{int(count)}/{int(total)} group papers cover this topic"
            self.say(f"- Nhóm {group} (hạt nhân: {core or 'chưa xác định'}): {share_vi}"
                     + (f"; bài: {listed}" if listed else ""),
                     f"- Group {group} (core: {core or 'unknown'}): {share_en}"
                     + (f"; papers: {listed}" if listed else ""))
        if len(leaders) > len(rows):
            self.facts.number(len(leaders), len(leaders) - len(rows))
            self.say(f"(+{len(leaders) - len(rows)} nhóm khác, tổng {len(leaders)} nhóm)",
                     f"(+{len(leaders) - len(rows)} more groups, {len(leaders)} in total)")
        self.notes.append("Nhóm là cộng đồng đồng tác giả trong bảng H9, có thể khác lab chính thức; "
                          "tác giả ngoài bảng H9 không thuộc nhóm nào.")
        self.answered = True
        self.updates.update(topic_id=topic_id, community_id=rows[0]["community_id"], venue_edition=edition,
                            edition_to=edition, conference=edition[:-4])

    def group_id(self):
        if self.parsed["group_id"]:
            return self.parsed["group_id"]
        names = self.parsed["author_names"]
        if names:
            lexicon = self.store.lexicon()["authors"]
            ids = sorted({author for name in names for author in lexicon[name]})
            members = self.store.table("communities")
            found = members[members.author_id.isin(ids)]
            if found.empty:
                raise data.Missing("tác giả này chưa thuộc nhóm nào trong bảng H9")
            if found.community_id.nunique() > 1:
                options = "; ".join(f"{row.author_id} → nhóm {row.community_id}" for row in found.itertuples())
                raise data.Missing(f"tên chưa rõ, hãy chọn một nhóm: {options}")
            return found.community_id.iloc[0]
        if re.search(router.GROUP_OF, router.fold(self.question)):
            raise data.Missing("chưa tìm thấy tác giả này trong bảng nhóm H9")
        if self.context.get("community_id"):
            return self.context["community_id"]
        raise data.Missing("chưa rõ nhóm nào; hãy nêu mã nhóm hoặc tên tác giả")

    def group_topics(self):
        group = self.group_id()
        members = self.store.table("communities")
        authors = sorted(members[members.community_id == group].author_id)
        if not authors:
            raise data.Missing(f"không có nhóm {group} trong bảng H9")
        named = self.parsed["group_id"] or self.parsed["author_names"]
        if self.parsed["years"] or self.parsed["conference"]:
            edition = self.edition()
        else:
            edition = None if named else self.context.get("venue_edition")
        core_id, core = self.core_of(group, edition)
        rows = self.store.query("trend_q1b", author_ids=authors, core_author_id=core_id, venue_edition=edition,
                                limit=1000)
        total = rows[0]["n_group_papers"] if rows else 0
        self.facts.id(group)
        self.facts.number(total)
        if edition:
            self.facts.edition(edition)
        self.say(f"Nhóm {group} (hạt nhân: {core or 'chưa xác định'}) ở {edition or 'mọi kỳ'}: {total} bài.",
                 f"Group {group} (core: {core or 'unknown'}) at {edition or 'all editions'}: {total} papers.")
        all_topics = [row for row in rows if row["topic_id"]]
        per_type, topics = {}, []
        for row in all_topics:
            kind = row["topic_type"]
            if per_type.get(kind, 0) < self.config["top_k"]:
                per_type[kind] = per_type.get(kind, 0) + 1
                topics.append(row)
        topics.sort(key=lambda row: (-row["n_topic_papers"], row["topic_type"], row["topic_id"]))
        if not topics:
            self.say("Chưa có chủ đề nào được trích từ các bài này.", "No topic was extracted from these papers.")
        for row in topics:
            self.facts.id(row["topic_id"])
            self.facts.name(row["topic_name"])
            self.facts.ratio(row["n_topic_papers"], row["n_group_text_papers"])
            listed = self.cite(row["source_papers"])
            counts = f"{row['n_topic_papers']}/{row['n_group_text_papers']}"
            ref = f"{row['topic_type']} {row['topic_name']} ({row['topic_id']})"
            self.say(f"- {ref}: {counts} bài; bài: {listed}", f"- {ref}: {counts} papers; papers: {listed}")
            for paper in row["source_papers"][:self.config["paper_limit"]]:
                self.node(paper["paper_id"], "Paper", paper.get("title") or paper["paper_id"],
                          cvf_url=paper.get("cvf_url"))
                self.node(row["topic_id"], row["topic_type"], row["topic_name"])
                self.edge(paper["paper_id"], row["topic_id"], "STUDIES")
        if len(all_topics) > len(topics):
            hidden = len(all_topics) - len(topics)
            self.facts.number(len(all_topics), hidden)
            self.say(f"(+{hidden} chủ đề khác, tổng {len(all_topics)} chủ đề)",
                     f"(+{hidden} more topics, {len(all_topics)} in total)")
        self.answered = True
        self.updates.update(community_id=group, venue_edition=edition)

    def org(self):
        topic_id, name = self.topic()
        edition = None
        if self.parsed["years"] or self.parsed["conference"]:
            edition = self.edition()
        elif self.parsed["refers"]:
            edition = self.context.get("venue_edition")
        country = self.parsed["by"] == "country"
        rows = self.store.query("trend_q3" if country else "trend_q1", topic_id=topic_id, venue_edition=edition,
                                limit=self.config["top_k"])
        if edition:
            self.facts.edition(edition)
        scope_vi, scope_en = edition or "mọi kỳ", edition or "all editions"
        if not rows:
            raise data.Missing(f"truy vấn không có kết quả cho {name} ({scope_vi})")
        first = rows[0]
        if first.get("topic_exists") is False:
            raise data.Missing(f"snapshot đồ thị không có chủ đề {name} ({topic_id})")
        if first.get("n_topic_papers") == 0:
            raise data.Missing(f"không có bài nào về {name} trong phạm vi {scope_vi}")
        key = "institution_id" if not country else "country_a"
        rows = [row for row in rows if row.get(key) is not None]
        if not rows:
            raise data.Missing(f"có {first['n_topic_papers']} bài về {name} nhưng không bài nào có "
                               + ("cặp quốc gia" if country else "thông tin tổ chức"))
        if country:
            self.say(f"Cặp quốc gia hợp tác về {name} ({topic_id}), {scope_vi}:",
                     f"Country pairs collaborating on {name} ({topic_id}), {scope_en}:")
        else:
            self.say(f"Tổ chức làm {name} ({topic_id}), {scope_vi}:",
                     f"Institutions working on {name} ({topic_id}), {scope_en}:")
        shown_rows = rows[:self.config["top_k"]]
        for row in shown_rows:
            papers = row.get("paper_ids") or [{k: p.get(k) for k in ("paper_id", "title", "cvf_url")}
                                              for p in row.get("source_papers") or []]
            listed = self.cite(papers) if papers else ""
            self.facts.number(row["n_papers"])
            count = str(row["n_papers"])
            if country:
                head = f"{row['country_a']} – {row['country_b']}"
            else:
                self.facts.id(row["institution_id"])
                self.facts.name(row["institution_name"])
                code = row.get("country_code")
                head = f"{row['institution_name']} ({row['institution_id']}{f', {code}' if code else ''})"
            if row.get("n_topic_papers") is not None:
                self.facts.ratio(row["n_papers"], row["n_topic_papers"])
                count = f"{row['n_papers']}/{row['n_topic_papers']}"
            self.say(f"- {head}: {count} bài" + (f"; bài: {listed}" if listed else ""),
                     f"- {head}: {count} papers" + (f"; papers: {listed}" if listed else ""))
        if len(shown_rows) == self.config["top_k"] and (
            shown_rows[-1]["n_papers"] == 1 or shown_rows[0]["n_papers"] == shown_rows[-1]["n_papers"]
        ):
            self.notes.append("Các mục cùng số bài được xếp theo mã ID; có thể còn mục khác hòa ở mức này.")
        if country:
            unique_paper_ids = {
                (p["paper_id"] if isinstance(p, dict) else p)
                for row in shown_rows
                for p in (row.get("paper_ids") or row.get("source_papers") or [])
            }
            if unique_paper_ids and sum(row["n_papers"] for row in shown_rows) > len(unique_paper_ids):
                self.notes.append("Một bài báo nhiều quốc gia có thể tạo ra nhiều cặp quốc gia trong danh sách trên.")
        if first.get("n_topic_papers_with_affiliation") is not None:
            self.facts.ratio(first["n_topic_papers_with_affiliation"], first["n_topic_papers"])
            covered = f"{first['n_topic_papers_with_affiliation']}/{first['n_topic_papers']}"
            self.say(f"Độ phủ: {covered} bài về chủ đề có thông tin tổ chức.",
                     f"Coverage: {covered} papers on the topic have affiliation data.")
        if first.get("n_topic_papers_with_country") is not None:
            self.facts.ratio(first["n_topic_papers_with_country"], first["n_topic_papers"])
            self.facts.number(first["n_topic_papers_with_international_pair"])
            covered = f"{first['n_topic_papers_with_country']}/{first['n_topic_papers']}"
            pairs = first["n_topic_papers_with_international_pair"]
            self.say(f"Độ phủ: {covered} bài về chủ đề có thông tin quốc gia; {pairs} bài có cặp quốc gia.",
                     f"Coverage: {covered} papers on the topic have country data; {pairs} papers have a country pair.")
        self.answered = True
        self.updates.update(topic_id=topic_id, venue_edition=edition)

    def out_of_scope(self):
        reason = self.parsed["reason"]
        self.say("Chưa xác định được: câu hỏi nằm ngoài phạm vi"
                 + (f" ({reason})" if reason else "") + f". {SCOPE}",
                 "Unknown: the question is out of scope. Only topic trends, co-author groups, institutions and "
                 "countries in the CVPR 2024–2026 and ICCV 2023, 2025 sample are covered.")


def slm_config(config):
    return load_slm_config() | config["slm"]


def summarise(turn, slm):
    instruction = ("Summarise DATA in at most two English sentences." if turn.parsed["lang"] == "en"
                   else "Tóm tắt DATA bằng tối đa hai câu tiếng Việt.")
    facts = [line for line in turn.lines if not line.startswith(("Bài nguồn", "Source papers"))]
    facts = [re.sub(rf" ?\((?:{ID_PREFIX})[^)]*\)|, author:[\w:]+|; (?:bài|papers): .*", "", line) for line in facts]
    prompt = EXPLAIN.format(instruction=instruction, facts="\n".join(facts[:2]))
    try:
        reply = slm.generate_text(prompt, turn.question, config=slm_config(turn.config)).strip()
    except (OSError, ValueError, RuntimeError) as error:
        turn.notes.append(f"Không có phần diễn giải: SLM không sẵn sàng ({type(error).__name__}).")
        return "", []
    problems = verify(reply, turn.facts)
    if turn.facts.label and turn.facts.label.casefold() not in reply.casefold():
        problems.append(f"thiếu nhãn: {turn.facts.label}")
    if problems:
        turn.notes.append("Đã bỏ phần diễn giải của SLM: có ID, số không có trong dữ liệu hoặc thiếu nhãn bằng chứng.")
        return "", problems
    return reply, []


def ask(question, context=None, *, store=None, slm=None, explain=True):
    started = time.perf_counter()
    store = store or data.Store()
    store.used = []
    context = dict(context or {})
    parsed = router.route(question, context, store.lexicon(), slm=slm,
                          config=slm_config(store.config) if slm else None)
    turn = Turn(question, parsed, context, store)
    try:
        years = [year for year in parsed["years"] if year not in (2023, 2024, 2025, 2026)]
        if years and parsed["intent"] != "out_of_scope":
            raise data.Missing(f"mẫu không có kỳ năm {', '.join(map(str, years))}")
        getattr(turn, parsed["intent"])()
    except data.Missing as error:
        turn.answered, turn.lines, turn.papers, turn.graph = False, [], {}, {}
        turn.say(f"Chưa xác định được: {error}.", f"Unknown: {error}.")
    violations = []
    if turn.answered:
        kept = []
        for line in turn.lines:
            problems = verify(line, turn.facts)
            violations += problems
            if not problems:
                kept.append(line)
        turn.lines = kept
    explanation = ""
    if explain and slm is not None and turn.answered:
        explanation, problems = summarise(turn, slm)
        violations += problems
    if turn.answered:
        context |= turn.updates | {"intent": parsed["intent"]}
    return {
        "question": question, "intent": parsed["intent"], "route_by": parsed["route_by"], "lang": parsed["lang"],
        "text": "\n".join(turn.lines), "explanation": explanation, "answered": turn.answered,
        "paper_ids": list(turn.papers), "papers": turn.papers, "sources": list(store.used),
        "fixture": any(source["fixture"] for source in store.used), "notes": turn.notes, "violations": violations,
        "context": context, "graph": list(turn.graph.values()),
        "latency_s": round(time.perf_counter() - started, 3),
    }
