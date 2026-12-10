"""Local attributed captures, official rules, and place review."""
from __future__ import annotations

import csv
import difflib
import io
import json
import math
import re
import zipfile
from datetime import date
from html.parser import HTMLParser
from urllib.parse import parse_qs
from xml.etree import ElementTree as ET

from backend.app import ApiError, _audit, _enum, _geo_result, _history, _id, _now, _rows, _text

TRUST = {
    "official_site": "Official site", "book_series": "Book and series",
    "creator": "Creator elsewhere", "community": "Community", "mine": "Mine",
}
ASSESSMENTS = ("ownership", "access", "structure", "route", "distance")
KINDS = {"map", "exclude", *ASSESSMENTS}
REGIONS = {"conus", "alaska"}
MAX_TEXT = 64 * 1024
MAX_GPX = 1024 * 1024
MAX_EXPORT = 32 * 1024 * 1024
MAX_PLACES = 500
TABLES = {
    "facts": "official_facts", "captures": "official_captures", "sources": "sources",
    "clues": "official_clues", "ideas": "hypotheses", "places": "official_places",
    "rules": "official_rules", "assets": "assets",
}
CHECK_NAMES = {
    "search": "Search map and exclusions", "ownership": "Public ownership",
    "access": "Legal access", "structure": "Connection to a structure",
    "route": "Route and equipment", "distance": "Property distance",
}


def record(db, inv, kind, ident):
    row = db.execute(f"SELECT * FROM {TABLES[kind]} WHERE investigation_id=? AND id=?", (inv, ident)).fetchone()
    if row is None:
        raise ApiError(404, f"{kind.capitalize()} record not found in this investigation")
    return dict(row)


def optional_record(db, inv, kind, ident):
    return record(db, inv, kind, ident) if ident else None


def parse_date(data, key, required=False):
    value = _text(data, key, 10, required)
    if value:
        try:
            if date.fromisoformat(value).isoformat() != value:
                raise ValueError()
        except ValueError as exc:
            raise ApiError(400, "Enter the date as YYYY-MM-DD") from exc
    return value


def dump(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def source_context(db, inv, source_id):
    row = db.execute("SELECT * FROM official_source_context WHERE investigation_id=? AND source_id=?",
                     (inv, source_id)).fetchone()
    return dict(row) if row else {"trust": "mine", "edition": "", "linked_from": None, "link_note": ""}


def official_capture(capture):
    return bool(capture and (capture["trust"] == "official_site" or capture["linked_from"]))


def fact_basis(db, inv, fact_id, category=None, official=False):
    fact = record(db, inv, "facts", fact_id)
    capture = optional_record(db, inv, "captures", fact["capture_id"])
    if (not fact["published"] or (category and fact["category"] != category) or
            (official and not official_capture(capture))):
        raise ApiError(409, "Choose a published fact with the required citation")
    return fact


def attach(db, inv, data):
    capture = optional_record(db, inv, "captures", data.get("capture_id"))
    return (capture["id"] if capture else None, _text(data, "excerpt", 4000, False))


def save_source(db, inv, data, source_id=None):
    ident = source_id or _id()
    previous = record(db, inv, "sources", ident) if source_id else None
    trust = _enum(data, "trust", set(TRUST), "mine")
    link = optional_record(db, inv, "captures", data.get("linked_from"))
    note = _text(data, "link_note", 1000, bool(link))
    if link and link["trust"] != "official_site":
        raise ApiError(400, "The linking capture must come from the official site")
    values = (_text(data, "title"), _text(data, "creator", 300, False),
              _text(data, "locator", 1000, False), _text(data, "acquisition_method", 500, False) or "Added locally")
    if previous:
        db.execute("UPDATE sources SET title=?,creator=?,locator=?,acquisition_method=? WHERE investigation_id=? AND id=?",
                   (*values, inv, ident))
    else:
        db.execute("INSERT INTO sources VALUES (?,?,?,?,?,?,?)", (ident, inv, *values, _now()))
    old_context = source_context(db, inv, ident)
    db.execute("INSERT INTO official_source_context VALUES (?,?,?,?,?,?) "
               "ON CONFLICT(investigation_id,source_id) DO UPDATE SET trust=excluded.trust,edition=excluded.edition,"
               "linked_from=excluded.linked_from,link_note=excluded.link_note",
               (inv, ident, trust, _text(data, "edition", 200, False), link["id"] if link else None, note))
    if previous:
        _history(db, inv, "source", ident, "official_source_updated",
                 {**previous, **old_context}, {**record(db, inv, "sources", ident), **source_context(db, inv, ident)})
    return ident


def save_capture(db, inv, data):
    asset = record(db, inv, "assets", data.get("asset_id"))
    existing = db.execute("SELECT id FROM official_captures WHERE investigation_id=? AND asset_id=?",
                          (inv, asset["id"])).fetchone()
    if existing:
        return existing["id"]
    context = source_context(db, inv, asset["source_id"])
    ident = _id()
    db.execute("INSERT INTO official_captures VALUES (?,?,?,?,?,?,?,?,?,?,?)",
               (ident, inv, asset["source_id"], asset["id"],
                _text(data, "series", 300, False) or asset["original_filename"], context["edition"],
                parse_date(data, "source_date"), context["trust"], context["linked_from"], context["link_note"], _now()))
    return ident


def save_fact(db, inv, data, ident=None):
    previous = record(db, inv, "facts", ident) if ident else None
    if previous and previous["published"]:
        raise ApiError(409, "Create a new fact to preserve the published citation")
    capture_id, excerpt = attach(db, inv, data)
    capture = optional_record(db, inv, "captures", capture_id)
    source_id = capture["source_id"] if capture else data.get("source_id") or None
    optional_record(db, inv, "sources", source_id)
    published = data.get("publish") is True
    statement = _text(data, "statement", 4000, published)
    locator = _text(data, "locator", 1000, published)
    if published and not source_id:
        raise ApiError(400, "Choose a source before publishing a fact")
    values = (source_id, capture_id, _text(data, "title"), statement, excerpt, locator,
              parse_date(data, "source_date") or (capture["source_date"] if capture else ""),
              _enum(data, "category", {"statement", "edition", "erratum", "checkpoint", "solved"}, "statement"),
              int(published))
    if previous:
        db.execute("UPDATE official_facts SET source_id=?,capture_id=?,title=?,statement=?,excerpt=?,locator=?,"
                   "source_date=?,category=?,published=? WHERE id=? AND investigation_id=?", (*values, ident, inv))
        _history(db, inv, "fact", ident, "fact_updated", previous, record(db, inv, "facts", ident))
    else:
        ident = _id()
        db.execute("INSERT INTO official_facts VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (ident, inv, *values, _now()))
    return ident


def save_clue(db, inv, data, ident=None):
    title = _text(data, "title")
    prompt = _text(data, "prompt", 4000, False)
    fact = data.get("solved_fact_id") or None
    if fact:
        fact_basis(db, inv, fact, category="solved", official=True)
    if ident:
        old = record(db, inv, "clues", ident)
        db.execute("UPDATE official_clues SET title=?,prompt=?,solved_fact_id=? WHERE investigation_id=? AND id=?",
                   (title, prompt, fact, inv, ident))
        _history(db, inv, "clue", ident, "clue_updated", old, record(db, inv, "clues", ident))
    else:
        ident = _id()
        db.execute("INSERT INTO official_clues VALUES (?,?,?,?,?,?)", (ident, inv, title, prompt, fact, _now()))
    return ident


def save_idea(db, inv, data, ident=None):
    previous = record(db, inv, "ideas", ident) if ident else None
    clue = optional_record(db, inv, "clues", data.get("clue_id"))
    capture, excerpt = attach(db, inv, data)
    checkpoint = data.get("checkpoint_fact_id") or None
    if checkpoint:
        fact_basis(db, inv, checkpoint, category="checkpoint", official=True)
    explanation = _text(data, "checkpoint_reason", 2000, bool(checkpoint))
    statement = _text(data, "title", 2000)
    criteria = _text(data, "test_criteria", 2000, False)
    old_context = None
    if previous:
        old_context = db.execute("SELECT * FROM official_ideas WHERE investigation_id=? AND idea_id=?", (inv, ident)).fetchone()
        db.execute("UPDATE hypotheses SET statement=?,test_criteria=? WHERE investigation_id=? AND id=?",
                   (statement, criteria, inv, ident))
    else:
        ident = _id()
        db.execute("INSERT INTO hypotheses VALUES (?,?,?,?,?)", (ident, inv, statement, criteria, _now()))
    db.execute("INSERT INTO official_ideas VALUES (?,?,?,?,?,?,?) "
               "ON CONFLICT(investigation_id,idea_id) DO UPDATE SET clue_id=excluded.clue_id,"
               "capture_id=excluded.capture_id,excerpt=excluded.excerpt,checkpoint_fact_id=excluded.checkpoint_fact_id,"
               "checkpoint_reason=excluded.checkpoint_reason",
               (inv, ident, clue["id"] if clue else None, capture, excerpt, checkpoint, explanation))
    if previous:
        updated_context = db.execute("SELECT * FROM official_ideas WHERE investigation_id=? AND idea_id=?", (inv, ident)).fetchone()
        _history(db, inv, "hypothesis", ident, "official_idea_updated", {**previous, **dict(old_context or {})},
                 {**record(db, inv, "ideas", ident), **dict(updated_context)})
    return ident


def link_fact(db, inv, idea_id, data):
    record(db, inv, "ideas", idea_id)
    fact = fact_basis(db, inv, data.get("fact_id"))
    relation = _enum(data, "relation", {"supports", "challenges"})
    before = db.execute("SELECT relation FROM official_fact_links WHERE investigation_id=? AND idea_id=? AND fact_id=?",
                        (inv, idea_id, fact["id"])).fetchone()
    db.execute("INSERT INTO official_fact_links VALUES (?,?,?,?,?) "
               "ON CONFLICT(investigation_id,idea_id,fact_id) DO UPDATE SET relation=excluded.relation",
               (inv, idea_id, fact["id"], relation, _now()))
    if before and before["relation"] != relation:
        _history(db, inv, "hypothesis", idea_id, "fact_link_updated",
                 {"fact_id": fact["id"], "relation": before["relation"]}, {"fact_id": fact["id"], "relation": relation})
    return idea_id


def geometry_json(raw, region, polygon_only=False):
    if not isinstance(raw, dict) or raw.get("type") not in (
            {"Polygon", "MultiPolygon"} if polygon_only else {"Point", "Polygon", "MultiPolygon"}):
        raise ApiError(400, "Draw a supported pin or polygon" if not polygon_only else "Provide a polygon or multipolygon")
    return _geo_result(lambda geo: geo.validate_annotation(raw, region, "exclude" if polygon_only else "none"))


def save_place(db, inv, data, ident=None):
    before = record(db, inv, "places", ident) if ident else None
    if not before and db.execute("SELECT COUNT(*) FROM official_places WHERE investigation_id=?", (inv,)).fetchone()[0] >= MAX_PLACES:
        raise ApiError(409, f"This investigation has reached the {MAX_PLACES}-place limit")
    raw = data.get("geometry")
    region = _enum(data, "region", REGIONS, "conus")
    capture, excerpt = attach(db, inv, data)
    values = (capture, excerpt, _text(data, "title"), region, geometry_json(raw, region) if raw is not None else None)
    if before:
        db.execute("UPDATE official_places SET capture_id=?,excerpt=?,title=?,region=?,geometry_json=? "
                   "WHERE investigation_id=? AND id=?", (*values, inv, ident))
        _history(db, inv, "place", ident, "place_updated", before, record(db, inv, "places", ident))
    else:
        ident = _id()
        db.execute("INSERT INTO official_places VALUES (?,?,?,?,?,?,?,?)", (ident, inv, *values, _now()))
    return ident


def link_place(db, inv, place_id, data):
    record(db, inv, "places", place_id)
    idea = record(db, inv, "ideas", data.get("idea_id"))
    db.execute("INSERT OR IGNORE INTO official_place_ideas VALUES (?,?,?)", (inv, place_id, idea["id"]))
    return place_id


def active_rules(db, inv, region):
    rows = _rows(db, "SELECT r.*,a.created_at AS reviewed_at,a.note AS review_note "
                 "FROM official_rules r JOIN official_rule_activations a ON a.rule_id=r.id "
                 "WHERE r.investigation_id=? AND r.region=? ORDER BY a.rowid DESC", (inv, region))
    active = {}
    for row in rows:
        active.setdefault(row["kind"], row)
    return active


def check_rows(db, inv, place, rules=None, spatial_only=False):
    rules = active_rules(db, inv, place["region"]) if rules is None else rules
    geojson = place["geometry_json"]

    def result(status, reason, rule=None, **details):
        return {"status": status, "reason": reason, "rule_id": rule["id"] if rule else None,
                "fact_id": rule["fact_id"] if rule else None, **details}

    def calculate(geo):
        geometry = geo.shape(json.loads(geojson))

        def shape(rule):
            return geo.shape(json.loads(rule["geometry_json"]))

        search, exclusion, distance = (rules.get(kind) for kind in ("map", "exclude", "distance"))
        excluded = shape(exclusion) if exclusion else None
        if excluded is not None and excluded.covers(geometry):
            map_result = result("fail", "The approved exclusion covers this place.", exclusion)
        elif not search:
            map_result = result("unknown", "Add and approve the search-map geometry.")
        else:
            area = shape(search)
            if area.disjoint(geometry):
                map_result = result("fail", "The place is outside the approved search map.", search)
            elif not area.covers(geometry) or (excluded is not None and excluded.intersects(geometry)):
                basis = exclusion if excluded is not None and excluded.intersects(geometry) else search
                overlap = geometry.intersection(area)
                if excluded is not None:
                    overlap = overlap.difference(excluded)
                map_result = result("unknown", "The area overlaps a rule boundary.", basis,
                                    eligible_geometry=geo.mapping(overlap))
            else:
                map_result = result("pass", "The place is covered by the approved search map and clear of loaded exclusions.", search)
        if exclusion:
            map_result["exclusion_fact_id"] = exclusion["fact_id"]
        distance_result = result("unknown", "No reviewed distance assessment or approved exclusion area.", distance)
        if distance and distance["geometry_json"]:
            prohibited = shape(distance)
            if prohibited.covers(geometry):
                distance_result = result("fail", "The approved distance exclusion covers this place.", distance)
            elif prohibited.disjoint(geometry):
                distance_result = result("unknown", "Outside the supplied exclusion geometry. Distance clearance has not been established.", distance)
            else:
                distance_result = result("unknown", "The area overlaps a distance exclusion boundary.", distance)
        return map_result, distance_result

    if geojson and any(kind in rules for kind in ("map", "exclude", "distance")):
        search, distance = _geo_result(calculate)
    else:
        explanation = "Draw or drop a place first." if not geojson else "No approved geometry or assessment."
        search, distance = result("unknown", explanation), result("unknown", explanation)
    checks = {"search": search}
    if spatial_only:
        return {**checks, "distance": distance}
    rows = _rows(db, "SELECT a.*,s.title AS source_title FROM official_assessments a "
                 "JOIN sources s ON s.id=a.source_id WHERE a.investigation_id=? AND a.place_id=? ORDER BY a.rowid DESC",
                 (inv, place["id"]))
    served = set()
    for kind in ASSESSMENTS:
        checks[kind] = distance if kind == "distance" else result(
            "unknown", "Draw or drop a place first." if not geojson else "No current sourced assessment.", rules.get(kind))
        if kind == "distance" and rules.get(kind, {}).get("geometry_json"):
            served.add(kind)
    for assessment in rows:
        kind = assessment["kind"]
        if kind in served:
            continue
        served.add(kind)
        rule = rules.get(kind)
        if geojson and assessment["place_geometry_json"] == geojson and assessment["rule_id"] == (rule["id"] if rule else None):
            checks[kind] = result(assessment["status"], assessment["note"], rule,
                                  source_title=assessment["source_title"], source_id=assessment["source_id"],
                                  checked_on=assessment["checked_on"], assessment_id=assessment["id"])
    return checks


def save_rule(db, inv, data):
    fact = fact_basis(db, inv, data.get("fact_id"), official=True)
    kind = _enum(data, "kind", KINDS)
    region = _enum(data, "region", REGIONS, "conus")
    raw = data.get("geometry")
    if kind in {"map", "exclude"} and raw is None:
        raise ApiError(400, "Provide the reviewed rule geometry")
    if raw is not None and kind not in {"map", "exclude", "distance"}:
        raise ApiError(400, "Use a sourced assessment for that check")
    ident = _id()
    db.execute("INSERT INTO official_rules VALUES (?,?,?,?,?,?,?,?)",
               (ident, inv, fact["id"], _text(data, "title"), kind, region,
                geometry_json(raw, region, polygon_only=True) if raw is not None else None, _now()))
    return ident


def activate(db, inv, rule_id, data):
    rule = record(db, inv, "rules", rule_id)
    if db.execute("SELECT 1 FROM official_rule_activations WHERE rule_id=?", (rule_id,)).fetchone():
        raise ApiError(409, "This rule version has already been approved")
    note = _text(data, "note", 2000)
    old = active_rules(db, inv, rule["region"])
    new = {**old, rule["kind"]: rule}
    changes = []
    for place in _rows(db, "SELECT * FROM official_places WHERE investigation_id=? AND region=?", (inv, rule["region"])):
        spatial = rule["kind"] in {"map", "exclude"}
        key = "search" if spatial else rule["kind"]
        before = check_rows(db, inv, place, old, spatial_only=spatial)[key]["status"]
        after = check_rows(db, inv, place, new, spatial_only=spatial)[key]["status"]
        if before != after:
            changes.append({"place_id": place["id"], "title": place["title"], "check": key, "before": before, "after": after})
    ident = _id()
    db.execute("INSERT INTO official_rule_activations VALUES (?,?,?,?,?,?)",
               (ident, inv, rule_id, note, dump(changes), _now()))
    return {"id": rule_id, "changes": changes}


def assess(db, inv, place_id, data):
    place = record(db, inv, "places", place_id)
    if not place["geometry_json"]:
        raise ApiError(409, "Draw or drop the place before assessing it")
    kind = _enum(data, "kind", set(ASSESSMENTS))
    rule = active_rules(db, inv, place["region"]).get(kind)
    if kind == "distance" and rule and rule["geometry_json"]:
        raise ApiError(409, "The approved exclusion geometry determines this result")
    source = record(db, inv, "sources", data.get("source_id"))
    ident = _id()
    db.execute("INSERT INTO official_assessments VALUES (?,?,?,?,?,?,?,?,?,?,?)",
               (ident, inv, place_id, rule["id"] if rule else None, source["id"], kind,
                _enum(data, "status", {"pass", "fail", "unknown"}), _text(data, "note", 2000),
                parse_date(data, "checked_on", True), place["geometry_json"], _now()))
    return ident


def read_gpx(service, inv, asset):
    if asset["size"] > MAX_GPX:
        raise ApiError(413, "GPX tracks must fit within 1 MiB")
    _, content = service.asset_content(inv, asset["id"])
    try:
        text = content.decode("utf-8-sig")
        if re.search(r"<!\s*(DOCTYPE|ENTITY)", text, re.IGNORECASE):
            raise ValueError()
        root = ET.fromstring(text)
        if root.tag.split("}")[-1] != "gpx":
            raise ValueError()
        segments = []
        points = 0
        for segment in root.findall(".//{*}trkseg"):
            positions = []
            for point in segment.findall("{*}trkpt"):
                lon, lat = float(point.attrib["lon"]), float(point.attrib["lat"])
                if not (-180 <= lon <= 180 and -90 <= lat <= 90 and math.isfinite(lon) and math.isfinite(lat)):
                    raise ValueError()
                positions.append([lon, lat])
                points += 1
                if points > 2000:
                    raise ApiError(413, "A GPX track can contain up to 2,000 points")
            if len(positions) >= 2:
                segments.append(positions)
        if not segments:
            raise ValueError()
        return {"type": "MultiLineString", "coordinates": segments}
    except (ValueError, UnicodeError, ET.ParseError, KeyError) as exc:
        raise ApiError(400, "Provide a valid UTF-8 GPX track with coordinate segments") from exc


def visit(db, service, inv, place_id, data):
    place = record(db, inv, "places", place_id)
    asset = optional_record(db, inv, "assets", data.get("asset_id"))
    track = read_gpx(service, inv, asset) if asset else None
    current = check_rows(db, inv, place)
    checklist = data.get("checklist", [])
    if (not isinstance(checklist, list) or len(checklist) > len(CHECK_NAMES) or
            any(not isinstance(item, str) or item not in CHECK_NAMES for item in checklist)):
        raise ApiError(400, "Use known checklist items")
    reviewed = {key: {**value, "reviewed_for_visit": key in checklist} for key, value in current.items()}
    ident = _id()
    db.execute("INSERT INTO official_visits VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
               (ident, inv, place_id, asset["id"] if asset else None, parse_date(data, "visited_on", True),
                _text(data, "route", 2000), _text(data, "coverage", 2000), _text(data, "conditions", 2000, False),
                _enum(data, "outcome", {"nothing_found", "observation", "ended_early"}),
                dump(reviewed), dump(track) if track else None, _now()))
    return ident


def summary(db, inv):
    sources = _rows(db, "SELECT s.*,COALESCE(x.trust,'mine') AS trust,COALESCE(x.edition,'') AS edition,"
                    "x.linked_from,COALESCE(x.link_note,'') AS link_note FROM sources s LEFT JOIN official_source_context x "
                    "ON x.investigation_id=s.investigation_id AND x.source_id=s.id "
                    "WHERE s.investigation_id=? ORDER BY s.rowid DESC", (inv,))
    captures = _rows(db, "SELECT c.*,a.original_filename,a.mime_type,a.size,a.sha256 FROM official_captures c "
                     "JOIN assets a ON a.id=c.asset_id WHERE c.investigation_id=? ORDER BY c.rowid DESC", (inv,))
    ideas = _rows(db, "SELECT h.*,x.clue_id,x.capture_id,x.excerpt,x.checkpoint_fact_id,x.checkpoint_reason "
                  "FROM hypotheses h LEFT JOIN official_ideas x ON x.investigation_id=h.investigation_id AND x.idea_id=h.id "
                  "WHERE h.investigation_id=? ORDER BY h.rowid DESC", (inv,))
    return {
        "sources": sources, "captures": captures, "ideas": ideas,
        "uncatalogued_originals": _rows(db, "SELECT a.id,a.source_id,a.original_filename FROM assets a "
                                         "WHERE a.investigation_id=? AND NOT EXISTS (SELECT 1 FROM official_captures c "
                                         "WHERE c.investigation_id=a.investigation_id AND c.asset_id=a.id) ORDER BY a.rowid DESC", (inv,)),
        "facts": _rows(db, "SELECT * FROM official_facts WHERE investigation_id=? ORDER BY rowid DESC", (inv,)),
        "clues": _rows(db, "SELECT * FROM official_clues WHERE investigation_id=? ORDER BY rowid DESC", (inv,)),
        "places": _rows(db, "SELECT * FROM official_places WHERE investigation_id=? ORDER BY rowid DESC", (inv,)),
        "place_ideas": _rows(db, "SELECT * FROM official_place_ideas WHERE investigation_id=?", (inv,)),
        "fact_links": _rows(db, "SELECT * FROM official_fact_links WHERE investigation_id=? ORDER BY rowid DESC", (inv,)),
        "rules": _rows(db, "SELECT r.*,a.created_at AS reviewed_at,a.note AS review_note,a.changes_json "
                       "FROM official_rules r LEFT JOIN official_rule_activations a ON a.rule_id=r.id "
                       "WHERE r.investigation_id=? ORDER BY r.rowid DESC", (inv,)),
        "active_rule_ids": [rule["id"] for region in sorted(REGIONS) for rule in active_rules(db, inv, region).values()],
    }


class CaptureParser(HTMLParser):
    """Extract bounded, inert text from a user-supplied HTML snapshot."""

    BLOCKS = {"article", "aside", "br", "div", "h1", "h2", "h3", "h4", "li", "main", "p", "section", "td", "tr"}
    OMIT = {"head", "iframe", "script", "style", "template", "noscript"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.ignored = []

    def handle_starttag(self, tag, attrs):
        if tag in self.OMIT:
            self.ignored.append(tag)
        elif not self.ignored and tag in self.BLOCKS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if self.ignored:
            if tag == self.ignored[-1]:
                self.ignored.pop()
        elif tag in self.BLOCKS:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.ignored:
            self.parts.append(data)

    def extract(self, raw):
        self.feed(raw)
        self.close()
        return "\n".join(line for value in "".join(self.parts).splitlines()
                         if (line := " ".join(value.split())))


def capture_text(db, service, inv, capture):
    asset = record(db, inv, "assets", capture["asset_id"])
    html = asset["original_filename"].lower().endswith((".html", ".htm"))
    if not html and asset["mime_type"] != "text/plain":
        return None
    if asset["size"] > (4 * MAX_TEXT if html else MAX_TEXT):
        raise ApiError(413, "This capture is too large for text selection. Open the original to quote it manually.")
    _, content = service.asset_content(inv, capture["asset_id"])
    try:
        raw = content.decode("utf-8-sig")
        parsed = CaptureParser().extract(raw) if html else raw
    except (UnicodeError, ValueError, AssertionError) as exc:
        raise ApiError(400, "Provide a valid UTF-8 text or HTML capture") from exc
    if len(parsed.encode("utf-8")) > MAX_TEXT:
        raise ApiError(413, "Extracted text exceeds the 64 KiB preview limit")
    return parsed


def capture_detail(db, service, inv, ident):
    capture = record(db, inv, "captures", ident)
    text = capture_text(db, service, inv, capture)
    previous = db.execute("SELECT p.* FROM official_captures p WHERE p.investigation_id=? AND p.source_id=? "
                          "AND p.edition=? AND p.series=? AND p.rowid < (SELECT rowid FROM official_captures WHERE id=?) "
                          "ORDER BY p.rowid DESC LIMIT 1",
                          (inv, capture["source_id"], capture["edition"], capture["series"], ident)).fetchone()
    diff = []
    if text is not None and previous:
        previous_text = capture_text(db, service, inv, previous)
        if previous_text is not None:
            before, after = previous_text.splitlines(), text.splitlines()
            if max(len(before), len(after)) > 3000:
                raise ApiError(413, "Compare captures with at most 3,000 lines each")
            for operation, start, end, first, last in difflib.SequenceMatcher(None, before, after).get_opcodes():
                if operation in {"replace", "delete"}:
                    diff.extend({"kind": "removed", "text": line} for line in before[start:end])
                if operation in {"replace", "insert"}:
                    diff.extend({"kind": "added", "text": line} for line in after[first:last])
    return {"capture": capture, "text": text, "previous_id": previous["id"] if previous else None, "diff": diff}


def get(db, service, inv, parts):
    if not parts:
        return summary(db, inv)
    if len(parts) == 2 and parts[0] == "captures":
        return capture_detail(db, service, inv, parts[1])
    if len(parts) == 2 and parts[0] == "places":
        place = record(db, inv, "places", parts[1])
        return {"place": place, "checks": check_rows(db, inv, place),
                "visits": _rows(db, "SELECT * FROM official_visits WHERE investigation_id=? AND place_id=? ORDER BY rowid DESC",
                                (inv, place["id"])),
                "assessments": _rows(db, "SELECT * FROM official_assessments WHERE investigation_id=? AND place_id=? ORDER BY rowid DESC",
                                     (inv, place["id"]))}
    raise ApiError(404, "Official workspace route not found")


def post(db, service, inv, parts, data):
    if not parts:
        raise ApiError(404, "Official workspace route not found")
    kind, *rest = parts
    edits = {"sources": save_source, "facts": save_fact, "clues": save_clue, "ideas": save_idea, "places": save_place}
    if kind in edits and len(rest) <= 1:
        result = {"id": edits[kind](db, inv, data, *rest)}
    elif kind == "captures" and not rest:
        result = {"id": save_capture(db, inv, data)}
    elif kind == "rules" and not rest:
        result = {"id": save_rule(db, inv, data)}
    elif len(rest) == 2:
        ident, action = rest
        if kind == "rules" and action == "activate":
            result = activate(db, inv, ident, data)
        elif kind == "ideas" and action == "facts":
            result = {"id": link_fact(db, inv, ident, data)}
        elif kind == "places" and action == "ideas":
            result = {"id": link_place(db, inv, ident, data)}
        elif kind == "places" and action == "assessments":
            result = {"id": assess(db, inv, ident, data)}
        elif kind == "places" and action == "visits":
            result = {"id": visit(db, service, inv, ident, data)}
        else:
            raise ApiError(404, "Official workspace route not found")
    else:
        raise ApiError(404, "Official workspace route not found")
    _audit(db, inv, "official_" + kind + "_" + (rest[-1] if len(rest) == 2 else "saved"), kind, result["id"])
    return result


def csv_bytes(rows):
    output = io.StringIO(newline="")
    if rows:
        writer = csv.DictWriter(output, fieldnames=list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow({key: "'" + value if isinstance(value, str) and
                             (value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\r", "\n", "\t")))
                             else value for key, value in row.items()})
    return output.getvalue().encode("utf-8")


def kml_bytes(places, visits):
    root = ET.Element("kml", xmlns="http://www.opengis.net/kml/2.2")
    document = ET.SubElement(root, "Document")

    def coordinates(parent, values):
        ET.SubElement(parent, "coordinates").text = " ".join(f"{lon},{lat}" for lon, lat in values)

    def polygon(parent, rings):
        item = ET.SubElement(parent, "Polygon")
        for index, ring in enumerate(rings):
            boundary = ET.SubElement(item, "outerBoundaryIs" if index == 0 else "innerBoundaryIs")
            coordinates(ET.SubElement(boundary, "LinearRing"), ring)

    for place in places:
        if not place["geometry_json"]:
            continue
        geometry = json.loads(place["geometry_json"])
        placemark = ET.SubElement(document, "Placemark")
        ET.SubElement(placemark, "name").text = place["title"]
        values = geometry["coordinates"]
        if geometry["type"] == "Point":
            coordinates(ET.SubElement(placemark, "Point"), [values])
        elif geometry["type"] == "Polygon":
            polygon(placemark, values)
        else:
            multi = ET.SubElement(placemark, "MultiGeometry")
            for rings in values:
                polygon(multi, rings)
    for item in visits:
        if item["track_json"]:
            placemark = ET.SubElement(document, "Placemark")
            ET.SubElement(placemark, "name").text = f"Visit {item['visited_on']}"
            multi = ET.SubElement(placemark, "MultiGeometry")
            for segment in json.loads(item["track_json"])["coordinates"]:
                coordinates(ET.SubElement(multi, "LineString"), segment)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def export(db, service, inv, query):
    options = parse_qs(query, keep_blank_values=True)
    if set(options) - {"format", "place"} or any(len(value) != 1 for value in options.values()):
        raise ApiError(400, "Choose one export format and optional place")
    format_name = options.get("format", ["zip"])[0]
    if format_name not in {"zip", "csv", "kml"}:
        raise ApiError(400, "Choose ZIP, CSV or KML")
    place_id = options.get("place", [""])[0]
    if place_id and format_name != "kml":
        raise ApiError(400, "Place selection is available for KML exports")
    if format_name == "csv":
        facts = _rows(db, "SELECT f.*,s.title AS source_title,COALESCE(c.trust,x.trust,'mine') AS trust,c.edition "
                      "FROM official_facts f LEFT JOIN sources s ON s.id=f.source_id "
                      "LEFT JOIN official_captures c ON c.id=f.capture_id LEFT JOIN official_source_context x ON x.source_id=s.id "
                      "WHERE f.investigation_id=? ORDER BY f.rowid DESC", (inv,))
        return ("facts.csv", "text/csv; charset=utf-8", csv_bytes(facts))
    places = ([record(db, inv, "places", place_id)] if place_id else
              _rows(db, "SELECT * FROM official_places WHERE investigation_id=? ORDER BY rowid DESC", (inv,)))
    visits = _rows(db, "SELECT * FROM official_visits WHERE investigation_id=? AND (?='' OR place_id=?)",
                   (inv, place_id, place_id))
    if format_name == "kml":
        return ("places.kml", "application/vnd.google-earth.kml+xml", kml_bytes(places, visits))
    originals = _rows(db, "SELECT * FROM assets WHERE investigation_id=? ORDER BY rowid", (inv,))
    original_size = sum(row["size"] for row in originals)
    if original_size > MAX_EXPORT:
        raise ApiError(413, "The export exceeds 32 MiB. Use CSV or KML for a smaller export.")
    workspace = summary(db, inv)
    workspace["visits"] = visits
    workspace["places"] = places
    workspace["assessments"] = _rows(db, "SELECT * FROM official_assessments WHERE investigation_id=?", (inv,))
    manifest = dump({"format": 1, "investigation_id": inv,
                     "originals": [{**row, "path": f"originals/{row['id']}.blob"} for row in originals]}).encode()
    records = {f"records/{kind}.csv": csv_bytes(rows) for kind, rows in workspace.items() if kind != "active_rule_ids"}
    records["records/workspace.json"] = dump(workspace).encode()
    records["places.kml"] = kml_bytes(places, visits)
    records["manifest.json"] = manifest
    if original_size + sum(map(len, records.values())) > MAX_EXPORT:
        raise ApiError(413, "The export exceeds 32 MiB. Use CSV or KML for a smaller export.")
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_STORED) as bundle:
        for name, content in records.items():
            bundle.writestr(name, content)
        for row in originals:
            _, content = service.asset_content(inv, row["id"])
            bundle.writestr(f"originals/{row['id']}.blob", content)
    return ("investigation-export.zip", "application/zip", output.getvalue())
