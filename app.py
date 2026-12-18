from datetime import datetime, timedelta
import fitz  # PyMuPDF
import streamlit as st

DEATH_REASONS = [
    "1. Low Viability",
    "2. Laid On",
    "3. Starvation",
    "4. Scours",
    "5. Savaged",
    "6. Spraddle Leg",
    "7. Shaker",
    "8. Deformed",
    "9. Injured",
    "10. Joint Infection",
    "11. TGE",
    "12. Pseudorabies",
    "13. Ruptures",
    "14. Greasy Pig",
    "15. Pneumonia",
    "16. Meningitis",
    "17. Other",
    "18. Unknown",
]

FOSTERING_REASONS = [
    "Fostering Reasons:",
    "1. Litter Size",
    "2. Pig Weight",
    "3. Poor Sow",
]


# ==========================================
# 1. PROCESSING LOGIC WITH DUPLEX GENERATION
# ==========================================
def process_sow_cards_bytes(pdf_bytes):
  input_doc = fitz.open(stream=pdf_bytes, filetype="pdf")
  output_doc = fitz.open()  # New document for interleaved front/back pages
  updated_count = 0

  for page_num in range(len(input_doc)):
    page = input_doc[page_num]
    page_rect = page.rect
    mid_y = page_rect.height / 2

    top_zone = fitz.Rect(0, 0, page_rect.width, mid_y)
    bottom_zone = fitz.Rect(0, mid_y, page_rect.width, page_rect.height)

    top_info = None
    bottom_info = None

    # --- PROCESS TOP CARD (FRONT) ---
    top_text = page.get_text("text", clip=top_zone)
    if (
        "ROYAL CRESCENT" in top_text
        or "TANDA FARMS" in top_text
        or "STREICHER" in top_text
        or "Parity" in top_text
    ):
      (
          should_dx,
          should_induce,
          stillborn_rects,
          breed_rects,
          max_parity,
          induce_date_str,
          sow_id,
          service_flags_list,
      ) = evaluate_sow_card(page, top_zone, top_text)

      card_updated = False
      top_info = {
          "sow_id": sow_id,
          "parity": str(max_parity + 1),
          "breed_rects": breed_rects,
          "service_flags": service_flags_list,
      }

      # 1. High-parity check for DX and Stillborns (Parity >= 3)
      if max_parity >= 3 and (should_dx or stillborn_rects):
        if should_dx:
          page.insert_text(
              fitz.Point(top_zone.x0 + 16, top_zone.y1 - 85),
              "DX",
              fontsize=20,
              color=(1, 0, 0),
              rotate=270,
          )

        if should_induce and induce_date_str:
          page.insert_text(
              fitz.Point(top_zone.x1 - 110, top_zone.y0 + 90),
              induce_date_str,
              fontsize=20,
              color=(1, 0, 0),
          )

        for rect in stillborn_rects:
          highlight = page.add_highlight_annot(rect)
          highlight.set_colors(stroke=(1, 1, 0))  # Yellow
          highlight.update()

        card_updated = True

      # 2. Breed/Service flag check runs for the LATEST parity regardless of max_parity
      if breed_rects:
        for rect, b_type in breed_rects:
          highlight = page.add_highlight_annot(rect)
          if b_type == "kanto":
            highlight.set_colors(stroke=(0, 0, 1))  # Blue
          elif b_type == "landrace":
            highlight.set_colors(stroke=(0, 1, 0))  # Green
          highlight.update()
        card_updated = True

      if card_updated:
        updated_count += 1

    # --- PROCESS BOTTOM CARD (FRONT) ---
    bottom_text = page.get_text("text", clip=bottom_zone)
    if (
        "ROYAL CRESCENT" in bottom_text
        or "TANDA FARMS" in bottom_text
        or "STREICHER" in bottom_text
        or "Parity" in bottom_text
    ):
      (
          should_dx,
          should_induce,
          stillborn_rects,
          breed_rects,
          max_parity,
          induce_date_str,
          sow_id,
          service_flags_list,
      ) = evaluate_sow_card(page, bottom_zone, bottom_text)

      card_updated = False
      bottom_info = {
          "sow_id": sow_id,
          "parity": str(max_parity + 1),
          "breed_rects": breed_rects,
          "service_flags": service_flags_list,
      }

      # 1. High-parity check for DX and Stillborns (Parity >= 3)
      if max_parity >= 3 and (should_dx or stillborn_rects):
        if should_dx:
          page.insert_text(
              fitz.Point(bottom_zone.x0 + 16, bottom_zone.y1 - 115),
              "DX",
              fontsize=20,
              color=(1, 0, 0),
              rotate=270,
          )

        if should_induce and induce_date_str:
          page.insert_text(
              fitz.Point(bottom_zone.x1 - 110, bottom_zone.y0 + 45),
              induce_date_str,
              fontsize=20,
              color=(1, 0, 0),
          )

        for rect in stillborn_rects:
          highlight = page.add_highlight_annot(rect)
          highlight.set_colors(stroke=(1, 1, 0))  # Yellow
          highlight.update()

        card_updated = True

      # 2. Breed/Service flag check runs for the LATEST parity regardless of max_parity
      if breed_rects:
        for rect, b_type in breed_rects:
          highlight = page.add_highlight_annot(rect)
          if b_type == "kanto":
            highlight.set_colors(stroke=(0, 0, 1))  # Blue
          elif b_type == "landrace":
            highlight.set_colors(stroke=(0, 1, 0))  # Green
          highlight.update()
        card_updated = True

      if card_updated:
        updated_count += 1

    # Append the modified front page to output doc
    output_doc.insert_pdf(input_doc, from_page=page_num, to_page=page_num)

    # --- GENERATE MATCHING BACK PAGE ---
    back_page = output_doc.new_page(
        width=page_rect.width, height=page_rect.height
    )
    draw_back_page_template(
        back_page, top_zone, top_info, bottom_zone, bottom_info
    )

  output_pdf_bytes = output_doc.tobytes()
  output_doc.close()
  input_doc.close()
  return output_pdf_bytes, updated_count


def _hline(page, x0, x1, y, width=0.9):
  page.draw_line(fitz.Point(x0, y), fitz.Point(x1, y), color=(0, 0, 0), width=width)


def _vline(page, x, y0, y1, width=0.9):
  page.draw_line(fitz.Point(x, y0), fitz.Point(x, y1), color=(0, 0, 0), width=width)


def _grid_rows(
    page, rect, n_rows, col_fracs, header_h=None, outer_w=1.3, inner_w=0.8
):
  page.draw_rect(rect, color=(0, 0, 0), width=outer_w)
  xs = [rect.x0]
  cur = rect.x0
  for f in col_fracs[:-1]:
    cur += rect.width * f
    xs.append(cur)
    _vline(page, cur, rect.y0, rect.y1, width=inner_w)
  xs.append(rect.x1)

  if header_h is not None:
    y_hdr = rect.y0 + header_h
    _hline(page, rect.x0, rect.x1, y_hdr, width=1.1)
    body_rows = max(n_rows - 1, 1)
    step = (rect.y1 - y_hdr) / body_rows
    for i in range(1, body_rows):
      _hline(page, rect.x0, rect.x1, y_hdr + i * step, width=inner_w)
  else:
    step = rect.height / n_rows
    for i in range(1, n_rows):
      _hline(page, rect.x0, rect.x1, rect.y0 + i * step, width=inner_w)
  return xs


def _draw_single_card_back(page, zone, info):
  m_x = zone.width * 0.015
  m_y = zone.height * 0.025
  card = fitz.Rect(zone.x0 + m_x, zone.y0 + m_y, zone.x1 - m_x, zone.y1 - m_y)

  left_w = card.width * 0.355
  gap = card.width * 0.012
  right_x0 = card.x0 + left_w + gap
  right_w = card.x1 - right_x0

  # --- TOP HEADER (SOW ID / Parity / Barn / Room / Pen) ---
  hdr_h = card.height * 0.145
  half_hdr = hdr_h * 0.5
  left_hdr = fitz.Rect(card.x0, card.y0, card.x0 + left_w, card.y0 + hdr_h)
  page.draw_rect(left_hdr, color=(0, 0, 0), width=1.4)
  _hline(page, left_hdr.x0, left_hdr.x1, card.y0 + half_hdr, width=1.3)

  id_split = left_hdr.x0 + left_w * 0.54
  par_lbl_split = left_hdr.x0 + left_w * 0.77
  _vline(page, id_split, card.y0, card.y0 + half_hdr, width=1.1)
  _vline(page, par_lbl_split, card.y0, card.y0 + half_hdr, width=1.1)

  barn_split = left_hdr.x0 + left_w * 0.38
  room_split = left_hdr.x0 + left_w * 0.72
  _vline(page, barn_split, card.y0 + half_hdr, left_hdr.y1, width=1.0)
  _vline(page, room_split, card.y0 + half_hdr, left_hdr.y1, width=1.0)

  page.insert_text(
      fitz.Point(card.x0 + 4, card.y0 + 11),
      "SOW ID:",
      fontsize=8.5,
      fontname="helv-bold",
  )
  page.insert_text(
      fitz.Point(id_split + 4, card.y0 + 11),
      "Parity",
      fontsize=8.5,
      fontname="helv",
  )
  page.insert_text(
      fitz.Point(card.x0 + 4, card.y0 + half_hdr + 11), "Barn:", fontsize=8.0
  )
  page.insert_text(
      fitz.Point(barn_split + 4, card.y0 + half_hdr + 11),
      "Room:",
      fontsize=8.0,
  )
  page.insert_text(
      fitz.Point(room_split + 4, card.y0 + half_hdr + 11), "Pen:", fontsize=8.0
  )

  parity_val_box = fitz.Rect(
      par_lbl_split, card.y0, left_hdr.x1, card.y0 + half_hdr
  )

  # --- FARROWING BLOCK ---
  farr_lbl_y = left_hdr.y1 + 9
  page.insert_text(
      fitz.Point(card.x0 + 1, farr_lbl_y),
      "Farrowing",
      fontsize=8.0,
      fontname="helv-bold",
  )
  farr_top = farr_lbl_y + 3
  farr_h = card.height * 0.345
  farr_rect = fitz.Rect(card.x0, farr_top, card.x0 + left_w, farr_top + farr_h)

  metrics = [
      "Born Alive",
      "Stillborn",
      "Mummified",
      "Birth Weight",
      "Litter ID",
      "Induced",
      "Assisted",
  ]
  date_w = left_w * 0.165
  m_w = (left_w - date_w) / len(metrics)
  col_fracs = [date_w / left_w] + [m_w / left_w] * len(metrics)
  hdr_box_h = farr_h * 0.62
  xs = _grid_rows(
      page,
      farr_rect,
      3,
      col_fracs,
      header_h=hdr_box_h,
      outer_w=1.4,
      inner_w=0.9,
  )

  page.insert_text(
      fitz.Point(card.x0 + 3, farr_top + hdr_box_h - 4), "Date", fontsize=7.5
  )
  for i, lbl in enumerate(metrics):
    x_pos = xs[i + 1] + m_w * 0.68
    y_pos = farr_top + hdr_box_h - 4
    page.insert_text(fitz.Point(x_pos, y_pos), lbl, fontsize=6.6, rotate=270)

  # --- PIGLET DEATH REASONS ---
  death_lbl_y = farr_rect.y1 + 10
  page.insert_text(
      fitz.Point(card.x0 + 1, death_lbl_y),
      "Piglet Death Reasons",
      fontsize=8.0,
      fontname="helv-bold",
  )
  death_top = death_lbl_y + 3
  death_rect = fitz.Rect(
      card.x0, death_top, card.x0 + left_w * 0.72, card.y1
  )
  d_xs = _grid_rows(
      page,
      death_rect,
      11,
      [0.30, 0.36, 0.34],
      header_h=death_rect.height / 11.0,
      outer_w=1.4,
      inner_w=0.75,
  )
  d_rh = death_rect.height / 11.0
  for lbl, x0 in zip(["Date", "Piglet(s)", "Reason"], d_xs[:-1]):
    page.insert_text(
        fitz.Point(x0 + 3, death_top + d_rh * 0.72), lbl, fontsize=6.8
    )

  list_x = death_rect.x1 + 5
  page.insert_text(
      fitz.Point(list_x, death_top + 7),
      "Death Reasons",
      fontsize=6.2,
      fontname="helv-bold",
  )
  step = (card.y1 - (death_top + 13)) / len(DEATH_REASONS)
  for i, txt in enumerate(DEATH_REASONS):
    page.insert_text(
        fitz.Point(list_x, death_top + 14 + i * step), txt, fontsize=5.3
    )

  # --- RIGHT SIDE: REMOVAL + NOTES ---
  rem_w = right_w * 0.125
  rem_rect = fitz.Rect(right_x0, card.y0, right_x0 + rem_w, farr_rect.y1)
  page.draw_rect(rem_rect, color=(0, 0, 0), width=1.4)
  _hline(page, rem_rect.x0, rem_rect.x1, card.y0 + half_hdr, width=1.2)
  _hline(
      page,
      rem_rect.x0,
      rem_rect.x1,
      left_hdr.y1 + rem_rect.height * 0.34,
      width=1.1,
  )

  page.insert_text(
      fitz.Point(rem_rect.x0 + 2, card.y0 + 8),
      "REMOVAL",
      fontsize=5.8,
      fontname="helv-bold",
  )
  page.insert_text(
      fitz.Point(rem_rect.x0 + 2, card.y0 + 16), "Date", fontsize=6.2
  )
  page.insert_text(
      fitz.Point(rem_rect.x0 + 2, card.y0 + half_hdr + 10),
      "Reason(s):",
      fontsize=5.8,
  )
  page.insert_text(
      fitz.Point(rem_rect.x0 + 2, card.y0 + half_hdr + 17),
      "Primary",
      fontsize=5.8,
  )
  page.insert_text(
      fitz.Point(rem_rect.x0 + 2, left_hdr.y1 + rem_rect.height * 0.34 + 10),
      "Secondary",
      fontsize=5.8,
  )

  notes_rect = fitz.Rect(rem_rect.x1 + gap, card.y0, card.x1, farr_rect.y1)
  page.draw_rect(notes_rect, color=(0, 0, 0), width=1.4)
  page.insert_text(
      fitz.Point(notes_rect.x0 + 5, notes_rect.y0 + 12),
      "Notes/Comments:",
      fontsize=8.2,
      fontname="helv-bold",
  )

  # --- RIGHT SIDE: FOSTERING / NURSING / WEANING ---
  mid_lbl_y = farr_rect.y1 + 10
  mid_top = mid_lbl_y + 3
  mid_h = card.height * 0.235

  fost_w = right_w * 0.31
  page.insert_text(
      fitz.Point(right_x0, mid_lbl_y),
      "Fostering",
      fontsize=7.6,
      fontname="helv-bold",
  )
  fost_rect = fitz.Rect(right_x0, mid_top, right_x0 + fost_w, mid_top + mid_h)
  f_xs = _grid_rows(
      page,
      fost_rect,
      6,
      [0.46, 0.54],
      header_h=mid_h / 6.0,
      outer_w=1.3,
      inner_w=0.75,
  )
  page.insert_text(
      fitz.Point(f_xs[0] + 3, mid_top + mid_h / 6.0 * 0.72),
      "Date",
      fontsize=6.5,
  )
  page.insert_text(
      fitz.Point(f_xs[1] + 3, mid_top + mid_h / 6.0 * 0.72),
      "Piglets(+/-)",
      fontsize=6.5,
  )

  nurs_x0 = fost_rect.x1 + gap * 1.4
  nurs_w = right_w * 0.265
  page.insert_text(
      fitz.Point(nurs_x0, mid_lbl_y),
      "Nursing On/Off",
      fontsize=7.6,
      fontname="helv-bold",
  )
  nurs_h = mid_h * 0.62
  nurs_rect = fitz.Rect(nurs_x0, mid_top, nurs_x0 + nurs_w, mid_top + nurs_h)
  n_xs = _grid_rows(
      page,
      nurs_rect,
      4,
      [0.46, 0.54],
      header_h=nurs_h / 4.0,
      outer_w=1.3,
      inner_w=0.75,
  )
  page.insert_text(
      fitz.Point(n_xs[0] + 3, mid_top + nurs_h / 4.0 * 0.72),
      "Date",
      fontsize=6.2,
  )
  page.insert_text(
      fitz.Point(n_xs[1] + 3, mid_top + nurs_h / 4.0 * 0.72),
      "Piglets(+/-)",
      fontsize=6.2,
  )

  fr_rect = fitz.Rect(
      nurs_x0, nurs_rect.y1 + 5, nurs_x0 + nurs_w, fost_rect.y1
  )
  page.draw_rect(fr_rect, color=(0, 0, 0), width=1.1)
  for i, line in enumerate(FOSTERING_REASONS):
    page.insert_text(
        fitz.Point(fr_rect.x0 + 5, fr_rect.y0 + 8 + i * 6.8),
        line,
        fontsize=5.8,
        fontname="helv-bold" if i == 0 else "helv",
    )

  wean_x0 = nurs_rect.x1 + gap * 1.4
  page.insert_text(
      fitz.Point(wean_x0, mid_lbl_y),
      "Weaning/Part Wean",
      fontsize=7.6,
      fontname="helv-bold",
  )
  wean_h = mid_h * 0.56
  wean_rect = fitz.Rect(wean_x0, mid_top, card.x1, mid_top + wean_h)
  w_xs = _grid_rows(
      page,
      wean_rect,
      3,
      [0.24, 0.24, 0.16, 0.36],
      header_h=wean_h / 3.0,
      outer_w=1.3,
      inner_w=0.75,
  )
  for lbl, x0 in zip(["Date", "Piglets", "Wt", "Destination"], w_xs[:-1]):
    page.insert_text(
        fitz.Point(x0 + 3, mid_top + wean_h / 3.0 * 0.72), lbl, fontsize=6.2
    )

  # --- RIGHT SIDE: TREATMENTS & MATING ---
  low_lbl_y = fost_rect.y1 + 10
  low_top = low_lbl_y + 3
  page.insert_text(
      fitz.Point(right_x0, low_lbl_y),
      "Treatments",
      fontsize=7.6,
      fontname="helv-bold",
  )
  treat_rect = fitz.Rect(right_x0, low_top, fost_rect.x1, card.y1)
  t_xs = _grid_rows(
      page,
      treat_rect,
      6,
      [0.24, 0.22, 0.54],
      header_h=treat_rect.height / 6.0,
      outer_w=1.3,
      inner_w=0.75,
  )
  for lbl, x0 in zip(["Date", "Dose", "Treatment"], t_xs[:-1]):
    page.insert_text(
        fitz.Point(x0 + 3, low_top + treat_rect.height / 6.0 * 0.72),
        lbl,
        fontsize=6.4,
    )

  mate_lbl_y = wean_rect.y1 + 9
  mate_top = mate_lbl_y + 3
  page.insert_text(
      fitz.Point(wean_x0, mate_lbl_y),
      "Mating",
      fontsize=7.6,
      fontname="helv-bold",
  )
  mate_rect = fitz.Rect(wean_x0, mate_top, card.x1, card.y1 - 11)
  m_xs = _grid_rows(
      page,
      mate_rect,
      4,
      [0.22, 0.32, 0.30, 0.16],
      header_h=mate_rect.height / 4.0,
      outer_w=1.3,
      inner_w=0.75,
  )
  m_hh = mate_rect.height / 4.0
  page.insert_text(
      fitz.Point(m_xs[0] + 3, mate_top + m_hh * 0.72), "Date", fontsize=6.2
  )
  page.insert_text(
      fitz.Point(m_xs[1] + 3, mate_top + m_hh * 0.52),
      "Boar / AI",
      fontsize=5.6,
  )
  page.insert_text(
      fitz.Point(m_xs[1] + 3, mate_top + m_hh * 0.90),
      "ID   Boar",
      fontsize=5.6,
  )
  page.insert_text(
      fitz.Point(m_xs[2] + 3, mate_top + m_hh * 0.72),
      "Technician",
      fontsize=6.2,
  )
  page.insert_text(
      fitz.Point(m_xs[3] + 3, mate_top + m_hh * 0.72), "Hour", fontsize=6.2
  )
  page.insert_text(
      fitz.Point(wean_x0 + 1, card.y1 - 1), "SWOV-006", fontsize=6.2
  )

  # --- DYNAMIC DATA OVERLAY ---
  if not info:
    return

  sow_id = info.get("sow_id", "")
  parity = info.get("parity", "")
  breed_rects = info.get("breed_rects", [])
  service_flags = info.get("service_flags", [])

  try:
    parity_num = int(parity)
  except ValueError:
    parity_num = 0

  is_high_parity_6 = parity_num >= 6
  is_high_parity_8 = parity_num >= 8
  parity_color = (1, 0, 0) if is_high_parity_6 else (0, 0, 0)

  id_color = (0, 0, 0)
  highlight_color = None
  if breed_rects:
    _, b_type = breed_rects[0]
    if b_type == "kanto":
      id_color = highlight_color = (0, 0, 1)
    elif b_type == "landrace":
      id_color = highlight_color = (0, 1, 0)
  if not highlight_color and is_high_parity_6:
    id_color = (1, 0, 0)

  if sow_id:
    page.insert_text(
        fitz.Point(card.x0 + 46, card.y0 + half_hdr - 4),
        sow_id,
        fontsize=12,
        color=id_color,
    )
  if parity:
    page.insert_text(
        fitz.Point(parity_val_box.x0 + 10, card.y0 + half_hdr - 4),
        parity,
        fontsize=12,
        color=parity_color,
    )
  if is_high_parity_8:
    page.draw_rect(
        fitz.Rect(
            parity_val_box.x0 - 1.5,
            parity_val_box.y0 - 1.5,
            parity_val_box.x1 + 1.5,
            parity_val_box.y1 + 1.5,
        ),
        color=(1, 0, 0),
        width=3.0,
    )
  if highlight_color and service_flags:
    flag_text = service_flags[0].upper()
    page.insert_text(
        fitz.Point(notes_rect.x1 - 48, notes_rect.y0 + 36),
        "*",
        fontsize=42,
        color=highlight_color,
    )
    page.insert_text(
        fitz.Point(notes_rect.x1 - 38, notes_rect.y0 + 24),
        flag_text,
        fontsize=13,
        color=highlight_color,
    )


def draw_back_page_template(page, top_zone, top_info, bottom_zone, bottom_info):
  for zone, info in [(top_zone, top_info), (bottom_zone, bottom_info)]:
    _draw_single_card_back(page, zone, info)


def evaluate_sow_card(page, zone, full_text):
  words = page.get_text("words", clip=zone)

  max_parity = 0
  sow_id = ""
  stillborn_records = []
  parity_headers = []
  flag_tokens = []
  service_flag_tokens = []
  service_flags_list = []
  average_x = float("inf")

  # Extract Sow ID flexibly handling colons, semicolons, or commas after prefix
  for prefix in ["TANDA FARMS", "ROYAL CRESCENT", "STREICHER"]:
    if prefix in full_text:
      try:
        parts = (
            full_text.replace(f"{prefix}:", prefix)
            .replace(f"{prefix};", prefix)
            .replace(f"{prefix},", prefix)
            .split(prefix)
        )
        if len(parts) > 1:
          id_candidate = (
              parts[1].strip().split()[0].replace(",", "").replace(";", "")
          )
          if id_candidate.isdigit() or id_candidate.isalnum():
            sow_id = id_candidate
            break
      except Exception:
        pass

  for i, w in enumerate(words):
    text = w[4].strip()

    if text == "Average":
      average_x = w[0]

    if text == "Stillborn":
      row_y = w[1]
      for ow in words:
        if (
            ow[1] >= row_y - 4
            and ow[1] <= row_y + 5
            and ow[0] > w[2]
            and ow[4].strip().replace(".", "").isdigit()
        ):
          val_str = ow[4].strip()
          try:
            val = float(val_str)
            x_center = (ow[0] + ow[2]) / 2
            stillborn_records.append((x_center, val, ow))
          except ValueError:
            pass

    # Strictly target parity headers across the top block
    if text == "Parity":
      row_y = w[1]
      for ow in words:
        if (
            ow[1] >= row_y - 4
            and ow[1] <= row_y + 6
            and ow[0] > w[2]
            and ow[4].strip().isdigit()
        ):
          p_val = int(ow[4].strip())
          if p_val > max_parity:
            max_parity = p_val
          x_center = (ow[0] + ow[2]) / 2
          parity_headers.append((p_val, x_center))

    if text == "Service":
      if i + 1 < len(words) and "Flag" in words[i + 1][4]:
        flag_row_y = w[1]
        for ow in words:
          if (
              ow[1] >= flag_row_y - 3
              and ow[1] <= flag_row_y + 5
              and ow[0] > w[2]
          ):
            x_center = (ow[0] + ow[2]) / 2
            service_flag_tokens.append((x_center, ow))

    if text == "Service" or text == "Farrow":
      if i + 1 < len(words) and "Flag" in words[i + 1][4]:
        flag_row_y = w[1]
        for ow in words:
          if (
              ow[1] >= flag_row_y - 3
              and ow[1] <= flag_row_y + 5
              and ow[0] > w[2]
          ):
            x_center = (ow[0] + ow[2]) / 2
            flag_tokens.append((x_center, ow[4].strip().lower()))

  parity_headers.sort(key=lambda x: x[1])
  stillborn_records.sort(key=lambda x: x[0])

  # Fallback if header scanning missed single-parity (Parity 0) layout positions
  if not parity_headers:
    max_parity = 0
    for w in words:
      if w[4].strip() == "0" and w[1] < zone.y0 + 100:
        parity_headers.append((0, (w[0] + w[2]) / 2))
        break
    if not parity_headers:
      parity_headers.append((0, 315))

  valid_stillborns = []
  for sx, val, ow in stillborn_records:
    if sx >= average_x - 10:
      continue
    valid_stillborns.append((sx, val, ow))

  stillborn_rects = []
  has_unresolved_high_stillborns = False
  has_latest_high_stillborn = False

  for idx, (sx, val, ow) in enumerate(valid_stillborns):
    p_num = max_parity
    if idx < len(parity_headers):
      p_num = parity_headers[idx][0]

    is_high = False
    if val >= 3.0:
      is_high = True
    elif sx > 450 and val >= 2.0:
      is_high = True

    if is_high:
      r = fitz.Rect(ow[0] - 2, ow[1] - 2, ow[2] + 2, ow[3] + 2)
      stillborn_rects.append(r)
      is_latest = (idx == len(valid_stillborns) - 1) or (p_num == max_parity)
      if is_latest:
        has_latest_high_stillborn = True

      subsequent_vals = [s[1] for s in valid_stillborns if s[0] > sx]
      if not subsequent_vals or any(v >= 2.0 for v in subsequent_vals):
        has_unresolved_high_stillborns = True

  latest_parity_flags = ""
  latest_service_flags = ""
  breed_rects = []

  # Track parity history flags and induction outcomes across columns
  historical_induced_clean_count = 0

  if parity_headers:
    idx = -1
    for h_idx, h in enumerate(parity_headers):
      if h[0] == max_parity:
        idx = h_idx
        break

    if idx != -1:
      target_header_x = parity_headers[idx][1]
      left_bound = (
          (parity_headers[idx - 1][1] + target_header_x) / 2
          if idx > 0
          else target_header_x - 60
      )
      right_bound = (
          (target_header_x + parity_headers[idx + 1][1]) / 2
          if idx < len(parity_headers) - 1
          else target_header_x + 80
      )

      for fx, ftext in flag_tokens:
        if left_bound <= fx < right_bound:
          latest_parity_flags += f" {ftext}"

      for fx, ow in service_flag_tokens:
        if left_bound <= fx < right_bound:
          val_str = ow[4].strip().lower()
          latest_service_flags += f" {val_str}"
          service_flags_list.append(val_str)
          if "kanto" in val_str or "meishan" in val_str:
            r = fitz.Rect(ow[0] - 2, ow[1] - 2, ow[2] + 2, ow[3] + 2)
            breed_rects.append((r, "kanto"))
          elif "landrace" in val_str:
            r = fitz.Rect(ow[0] - 2, ow[1] - 2, ow[2] + 2, ow[3] + 2)
            breed_rects.append((r, "landrace"))

    # Scan past parities specifically for 2+ consecutive 'i' (induce) flags
    consecutive_i_count = 0
    for h_idx in range(len(parity_headers) - 1, -1, -1):
      h_x = parity_headers[h_idx][1]
      p_lbound = (
          (parity_headers[h_idx - 1][1] + h_x) / 2
          if h_idx > 0
          else h_x - 60
      )
      p_rbound = (
          (h_x + parity_headers[h_idx + 1][1]) / 2
          if h_idx < len(parity_headers) - 1
          else h_x + 80
      )

      has_i_flag = False
      for fx, ftext in flag_tokens:
        if p_lbound <= fx < p_rbound and "i" in ftext.split():
          has_i_flag = True
          break

      if has_i_flag:
        consecutive_i_count += 1
      else:
        break

    historical_induced_clean_count = consecutive_i_count

  has_recent_combined_flag = (
      "i" in latest_parity_flags and "dx" in latest_parity_flags
  )
  has_early_service_flag = "early" in latest_service_flags

  latest_stillborn_val = valid_stillborns[-1][1] if valid_stillborns else 0.0
  parity_5_stillborn_trigger = max_parity >= 5 and latest_stillborn_val >= 2.0

  should_induce = (
      max_parity >= 4
      and (
          has_recent_combined_flag
          or has_unresolved_high_stillborns
          or has_latest_high_stillborn
      )
  ) or parity_5_stillborn_trigger

  should_dx = (
      max_parity >= 3
      and (
          has_recent_combined_flag
          or has_unresolved_high_stillborns
          or has_latest_high_stillborn
      )
  ) or parity_5_stillborn_trigger

  induce_date_str = "Sep. 29"
  try:
    due_date = None
    day115 = None

    if "dueday:" in full_text:
      parts = full_text.split("dueday:")
      date_part = parts[1].strip().split()[0].replace(";", "")
      due_date = datetime.strptime(date_part, "%m/%d/%y")

    if "115day:" in full_text:
      parts = full_text.split("115day:")
      date_part = parts[1].strip().split()[0].replace(";", "")
      day115 = datetime.strptime(date_part, "%m/%d/%y")

    if due_date and day115:
      diff_days = (due_date - day115).days

      is_inertia_locked = (
          historical_induced_clean_count >= 2
          and not has_unresolved_high_stillborns
      )

      if is_inertia_locked:
        target_date = day115 - timedelta(hours=24)
      else:
        if diff_days == -2:
          target_date = day115 - timedelta(hours=72)  # Target Day 113 farrow
        elif diff_days in [-1, 0, 1]:
          target_date = day115 - timedelta(hours=48)  # Target Day 114 farrow
        elif diff_days in [2, 3]:
          target_date = day115 - timedelta(hours=24)  # Target Day 115 farrow
        else:  # 4, 5, 6
          target_date = day115

      if has_early_service_flag:
        target_date -= timedelta(days=1)

      absolute_floor = day115 - timedelta(hours=72)
      if target_date < absolute_floor:
        target_date = absolute_floor

      month_str = target_date.strftime("%b")
      day_str = target_date.strftime("%d").lstrip("0")
      induce_date_str = f"{month_str}. {day_str}"
  except Exception:
    pass

  return (
      should_dx,
      should_induce,
      stillborn_rects,
      breed_rects,
      max_parity,
      induce_date_str,
      sow_id,
      service_flags_list,
  )


# ==========================================
# 2. STREAMLIT USER INTERFACE
# ==========================================
st.set_page_config(
    page_title="Sow Card Batch Processor", page_icon="📋", layout="centered"
)

st.title("📋 Sow Card Batch Processor")
st.markdown(
    "Upload your raw sow history record PDF. The app will evaluate parities,"
    " flag health metrics, and output a ready-to-print file."
)

uploaded_file = st.file_uploader(
    "Choose a sow card PDF file", type=["pdf"], key="sow_upload"
)

if uploaded_file is not None:
  st.success("File uploaded successfully!")

  file_details = {
      "FileName": uploaded_file.name,
      "FileSize": f"{uploaded_file.size / 1024:.2f} KB",
  }
  st.json(file_details)

  if st.button("Process Cards"):
    with st.spinner("Processing sow cards and interleaving back pages..."):
      pdf_bytes = uploaded_file.read()
      processed_bytes, count = process_sow_cards_bytes(pdf_bytes)

      st.success(
          f"Processing complete! Flagged {count} qualifying card sections."
      )

      st.download_button(
          label="📥 Download Processed PDF",
          data=processed_bytes,
          file_name=f"duplex_{uploaded_file.name}",
          mime="application/pdf",
      )
