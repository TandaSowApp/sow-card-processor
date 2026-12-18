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
# 1. YOUR PROCESSING LOGIC WITH DUPLEX GENERATION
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


def _draw_grid(page, rect, rows, col_widths, line_color=(0, 0, 0), width=0.7):
  """Draws an outer rectangle plus internal horizontal and vertical grid lines."""
  page.draw_rect(rect, color=line_color, width=width)

  # Vertical dividers
  cur_x = rect.x0
  for w in col_widths[:-1]:
    cur_x += w
    page.draw_line(
        fitz.Point(cur_x, rect.y0),
        fitz.Point(cur_x, rect.y1),
        color=line_color,
        width=width,
    )

  # Horizontal dividers
  if rows > 1:
    row_h = rect.height / rows
    for r in range(1, rows):
      y = rect.y0 + r * row_h
      page.draw_line(
          fitz.Point(rect.x0, y),
          fitz.Point(rect.x1, y),
          color=line_color,
          width=width,
      )


def _draw_farrowing_block(page, rect, line_color=(0, 0, 0)):
  """Draws the Farrowing section with rotated column headers and data rows."""
  page.insert_text(
      fitz.Point(rect.x0 + 2, rect.y0 + 8),
      "Farrowing",
      fontsize=7.5,
      fontname="helv",
      color=line_color,
  )

  table_top = rect.y0 + 11
  header_h = 44
  body_rows = 4
  body_h = max(rect.height - (table_top - rect.y0) - header_h, 24)
  row_h = body_h / body_rows

  date_w = rect.width * 0.22
  metric_cols = [
      "Born Alive",
      "Stillborn",
      "Mummified",
      "Birth Weight",
      "Litter ID",
      "Induced",
      "Assisted",
  ]
  m_w = (rect.width - date_w) / len(metric_cols)

  full_table = fitz.Rect(
      rect.x0, table_top, rect.x1, table_top + header_h + body_h
  )
  page.draw_rect(full_table, color=line_color, width=0.7)

  # Header bottom line
  page.draw_line(
      fitz.Point(rect.x0, table_top + header_h),
      fitz.Point(rect.x1, table_top + header_h),
      color=line_color,
      width=0.8,
  )

  # "Date" header label
  page.insert_text(
      fitz.Point(rect.x0 + 4, table_top + header_h - 6),
      "Date",
      fontsize=7.5,
      fontname="helv",
      color=line_color,
  )

  # Vertical column dividers & rotated headers
  cur_x = rect.x0 + date_w
  for label in metric_cols:
    page.draw_line(
        fitz.Point(cur_x, table_top),
        fitz.Point(cur_x, full_table.y1),
        color=line_color,
        width=0.7,
    )
    page.insert_text(
        fitz.Point(cur_x + m_w * 0.65, table_top + header_h - 3),
        label,
        fontsize=6.5,
        fontname="helv",
        color=line_color,
        rotate=270,
    )
    cur_x += m_w

  # Horizontal row lines for farrowing entries
  for r in range(1, body_rows):
    y = table_top + header_h + r * row_h
    page.draw_line(
        fitz.Point(rect.x0, y),
        fitz.Point(rect.x1, y),
        color=line_color,
        width=0.6,
    )


def _draw_death_reasons_block(page, rect, line_color=(0, 0, 0)):
  """Draws Piglet Death Reasons entry grid on left and numbered list (1-18) on right."""
  page.insert_text(
      fitz.Point(rect.x0 + 2, rect.y0 + 8),
      "Piglet Death Reasons",
      fontsize=7.5,
      fontname="helv",
      color=line_color,
  )

  grid_top = rect.y0 + 11
  grid_w = rect.width * 0.64
  list_x = rect.x0 + grid_w + 4

  rows = 6
  col_w = grid_w / 3.0
  grid_rect = fitz.Rect(rect.x0, grid_top, rect.x0 + grid_w, rect.y1)
  _draw_grid(
      page,
      grid_rect,
      rows,
      [col_w, col_w, col_w],
      line_color=line_color,
      width=0.65,
  )

  row_h = grid_rect.height / rows
  page.insert_text(
      fitz.Point(rect.x0 + 3, grid_top + row_h * 0.72),
      "Date",
      fontsize=6.5,
      color=line_color,
  )
  page.insert_text(
      fitz.Point(rect.x0 + col_w + 3, grid_top + row_h * 0.72),
      "Piglet(s)",
      fontsize=6.5,
      color=line_color,
  )
  page.insert_text(
      fitz.Point(rect.x0 + 2 * col_w + 3, grid_top + row_h * 0.72),
      "Reason",
      fontsize=6.5,
      color=line_color,
  )

  page.insert_text(
      fitz.Point(list_x, grid_top + 6),
      "Death Reasons",
      fontsize=6.2,
      fontname="helv",
      color=line_color,
  )
  step_y = max((rect.y1 - (grid_top + 10)) / len(DEATH_REASONS), 4.2)
  for i, item in enumerate(DEATH_REASONS):
    y_pos = grid_top + 12 + i * step_y
    if y_pos <= rect.y1:
      page.insert_text(
          fitz.Point(list_x, y_pos),
          item,
          fontsize=5.0,
          fontname="helv",
          color=line_color,
      )


def _draw_single_card_back(page, zone, info):
  """Draws the full SWOV-006 back layout inside a half-page zone and overlays dynamic data."""
  pad_x = 14
  pad_y = 10
  card = fitz.Rect(
      zone.x0 + pad_x,
      zone.y0 + pad_y,
      zone.x1 - pad_x,
      zone.y1 - pad_y,
  )

  left_w = card.width * 0.44
  gap_x = 8
  right_x0 = card.x0 + left_w + gap_x

  # --- LEFT COLUMN ---
  id_box = fitz.Rect(
      card.x0, card.y0, card.x0 + left_w * 0.56, card.y0 + 20
  )
  par_box = fitz.Rect(
      id_box.x1, card.y0, card.x0 + left_w * 0.84, card.y0 + 20
  )
  par_extra = fitz.Rect(
      par_box.x1, card.y0, card.x0 + left_w, card.y0 + 20
  )

  for r in (id_box, par_box, par_extra):
    page.draw_rect(r, color=(0, 0, 0), width=0.8)

  page.insert_text(
      fitz.Point(id_box.x0 + 3, id_box.y0 + 7),
      "SOW ID:",
      fontsize=6.5,
      color=(0, 0, 0),
  )
  page.insert_text(
      fitz.Point(par_box.x0 + 3, par_box.y0 + 7),
      "Parity",
      fontsize=6.5,
      color=(0, 0, 0),
  )

  brp_y0 = id_box.y1
  brp_h = 18
  barn_box = fitz.Rect(
      card.x0, brp_y0, card.x0 + left_w * 0.42, brp_y0 + brp_h
  )
  room_box = fitz.Rect(
      barn_box.x1, brp_y0, card.x0 + left_w * 0.74, brp_y0 + brp_h
  )
  pen_box = fitz.Rect(
      room_box.x1, brp_y0, card.x0 + left_w, brp_y0 + brp_h
  )

  for r in (barn_box, room_box, pen_box):
    page.draw_rect(r, color=(0, 0, 0), width=0.7)

  page.insert_text(
      fitz.Point(barn_box.x0 + 3, barn_box.y0 + 7),
      "Barn:",
      fontsize=6.5,
      color=(0, 0, 0),
  )
  page.insert_text(
      fitz.Point(room_box.x0 + 3, room_box.y0 + 7),
      "Room:",
      fontsize=6.5,
      color=(0, 0, 0),
  )
  page.insert_text(
      fitz.Point(pen_box.x0 + 3, pen_box.y0 + 7),
      "Pen:",
      fontsize=6.5,
      color=(0, 0, 0),
  )

  farr_rect = fitz.Rect(
      card.x0,
      pen_box.y1 + 3,
      card.x0 + left_w,
      card.y0 + card.height * 0.56,
  )
  _draw_farrowing_block(page, farr_rect)

  death_rect = fitz.Rect(
      card.x0, farr_rect.y1 + 4, card.x0 + left_w, card.y1
  )
  _draw_death_reasons_block(page, death_rect)

  # --- RIGHT COLUMN ---
  right_w = card.x1 - right_x0
  rem_w = right_w * 0.20
  notes_x0 = right_x0 + rem_w + 4
  top_right_h = card.height * 0.26

  rem_rect = fitz.Rect(
      right_x0, card.y0, right_x0 + rem_w, card.y0 + top_right_h
  )
  page.draw_rect(rem_rect, color=(0, 0, 0), width=0.8)
  rem_h3 = top_right_h / 3.0
  page.draw_line(
      fitz.Point(rem_rect.x0, rem_rect.y0 + rem_h3),
      fitz.Point(rem_rect.x1, rem_rect.y0 + rem_h3),
      color=(0, 0, 0),
      width=0.7,
  )
  page.draw_line(
      fitz.Point(rem_rect.x0, rem_rect.y0 + 2 * rem_h3),
      fitz.Point(rem_rect.x1, rem_rect.y0 + 2 * rem_h3),
      color=(0, 0, 0),
      width=0.7,
  )

  page.insert_text(
      fitz.Point(rem_rect.x0 + 2, rem_rect.y0 + 7),
      "REMOVAL",
      fontsize=5.8,
      color=(0, 0, 0),
  )
  page.insert_text(
      fitz.Point(rem_rect.x0 + 2, rem_rect.y0 + 14),
      "Date",
      fontsize=6.0,
      color=(0, 0, 0),
  )
  page.insert_text(
      fitz.Point(rem_rect.x0 + 2, rem_rect.y0 + rem_h3 + 8),
      "Reason(s):",
      fontsize=5.8,
      color=(0, 0, 0),
  )
  page.insert_text(
      fitz.Point(rem_rect.x0 + 2, rem_rect.y0 + rem_h3 + 15),
      "Primary",
      fontsize=5.8,
      color=(0, 0, 0),
  )
  page.insert_text(
      fitz.Point(rem_rect.x0 + 2, rem_rect.y0 + 2 * rem_h3 + 8),
      "Secondary",
      fontsize=5.8,
      color=(0, 0, 0),
  )

  notes_rect = fitz.Rect(
      notes_x0, card.y0, card.x1, card.y0 + top_right_h
  )
  page.draw_rect(notes_rect, color=(0, 0, 0), width=0.8)
  page.insert_text(
      fitz.Point(notes_rect.x0 + 4, notes_rect.y0 + 9),
      "Notes/Comments:",
      fontsize=7.5,
      color=(0, 0, 0),
  )

  mid_y0 = notes_rect.y1 + 6
  mid_h = card.height * 0.25

  fost_w = right_w * 0.44
  fost_rect = fitz.Rect(
      right_x0, mid_y0, right_x0 + fost_w, mid_y0 + mid_h
  )
  page.insert_text(
      fitz.Point(fost_rect.x0 + 2, fost_rect.y0 + 7),
      "Fostering",
      fontsize=7.2,
      color=(0, 0, 0),
  )
  fost_grid = fitz.Rect(
      fost_rect.x0, fost_rect.y0 + 10, fost_rect.x1, fost_rect.y1
  )
  _draw_grid(page, fost_grid, 5, [fost_w * 0.45, fost_w * 0.55], width=0.65)
  frow_h = fost_grid.height / 5.0
  page.insert_text(
      fitz.Point(fost_grid.x0 + 3, fost_grid.y0 + frow_h * 0.72),
      "Date",
      fontsize=6.2,
      color=(0, 0, 0),
  )
  page.insert_text(
      fitz.Point(fost_grid.x0 + fost_w * 0.45 + 3, fost_grid.y0 + frow_h * 0.72),
      "Piglets(+/-)",
      fontsize=6.2,
      color=(0, 0, 0),
  )

  nurs_x0 = fost_rect.x1 + 6
  nurs_w = card.x1 - nurs_x0
  page.insert_text(
      fitz.Point(nurs_x0 + 2, mid_y0 + 7),
      "Nursing On/Off",
      fontsize=7.0,
      color=(0, 0, 0),
  )
  nurs_grid_h = mid_h * 0.52
  nurs_grid = fitz.Rect(
      nurs_x0, mid_y0 + 10, card.x1, mid_y0 + 10 + nurs_grid_h
  )
  _draw_grid(page, nurs_grid, 3, [nurs_w * 0.45, nurs_w * 0.55], width=0.65)
  nrow_h = nurs_grid.height / 3.0
  page.insert_text(
      fitz.Point(nurs_grid.x0 + 3, nurs_grid.y0 + nrow_h * 0.72),
      "Date",
      fontsize=6.0,
      color=(0, 0, 0),
  )
  page.insert_text(
      fitz.Point(nurs_grid.x0 + nurs_w * 0.45 + 3, nurs_grid.y0 + nrow_h * 0.72),
      "Piglets(+/-)",
      fontsize=6.0,
      color=(0, 0, 0),
  )

  f_reasons_y0 = nurs_grid.y1 + 4
  f_reasons_rect = fitz.Rect(nurs_x0, f_reasons_y0, card.x1, fost_rect.y1)
  page.draw_rect(f_reasons_rect, color=(0, 0, 0), width=0.65)
  for idx, line in enumerate(FOSTERING_REASONS):
    page.insert_text(
        fitz.Point(f_reasons_rect.x0 + 4, f_reasons_rect.y0 + 7 + idx * 6.5),
        line,
        fontsize=5.8,
        color=(0, 0, 0),
    )

  low_y0 = fost_rect.y1 + 6
  low_h = card.y1 - low_y0

  treat_w = right_w * 0.44
  page.insert_text(
      fitz.Point(right_x0 + 2, low_y0 + 7),
      "Treatments",
      fontsize=7.2,
      color=(0, 0, 0),
  )
  treat_grid = fitz.Rect(
      right_x0, low_y0 + 10, right_x0 + treat_w, card.y1
  )
  _draw_grid(
      page,
      treat_grid,
      5,
      [treat_w * 0.25, treat_w * 0.22, treat_w * 0.53],
      width=0.65,
  )
  trow_h = treat_grid.height / 5.0
  page.insert_text(
      fitz.Point(treat_grid.x0 + 2, treat_grid.y0 + trow_h * 0.72),
      "Date",
      fontsize=6.0,
      color=(0, 0, 0),
  )
  page.insert_text(
      fitz.Point(treat_grid.x0 + treat_w * 0.25 + 2, treat_grid.y0 + trow_h * 0.72),
      "Dose",
      fontsize=6.0,
      color=(0, 0, 0),
  )
  page.insert_text(
      fitz.Point(treat_grid.x0 + treat_w * 0.47 + 2, treat_grid.y0 + trow_h * 0.72),
      "Treatment",
      fontsize=6.0,
      color=(0, 0, 0),
  )

  wean_x0 = treat_grid.x1 + 6
  wean_w = card.x1 - wean_x0
  wean_h = low_h * 0.40
  page.insert_text(
      fitz.Point(wean_x0 + 2, low_y0 + 7),
      "Weaning/Part Wean",
      fontsize=7.0,
      color=(0, 0, 0),
  )
  wean_grid = fitz.Rect(
      wean_x0, low_y0 + 10, card.x1, low_y0 + 10 + wean_h
  )
  _draw_grid(
      page,
      wean_grid,
      3,
      [wean_w * 0.25, wean_w * 0.25, wean_w * 0.16, wean_w * 0.34],
      width=0.65,
  )
  wrow_h = wean_grid.height / 3.0
  page.insert_text(
      fitz.Point(wean_grid.x0 + 2, wean_grid.y0 + wrow_h * 0.72),
      "Date",
      fontsize=5.8,
      color=(0, 0, 0),
  )
  page.insert_text(
      fitz.Point(wean_grid.x0 + wean_w * 0.25 + 2, wean_grid.y0 + wrow_h * 0.72),
      "Piglets",
      fontsize=5.8,
      color=(0, 0, 0),
  )
  page.insert_text(
      fitz.Point(wean_grid.x0 + wean_w * 0.50 + 2, wean_grid.y0 + wrow_h * 0.72),
      "Wt",
      fontsize=5.8,
      color=(0, 0, 0),
  )
  page.insert_text(
      fitz.Point(wean_grid.x0 + wean_w * 0.66 + 2, wean_grid.y0 + wrow_h * 0.72),
      "Destination",
      fontsize=5.8,
      color=(0, 0, 0),
  )

  mate_y0 = wean_grid.y1 + 5
  page.insert_text(
      fitz.Point(wean_x0 + 2, mate_y0 + 6),
      "Mating",
      fontsize=7.0,
      color=(0, 0, 0),
  )
  mate_grid = fitz.Rect(wean_x0, mate_y0 + 9, card.x1, card.y1 - 9)
  _draw_grid(
      page,
      mate_grid,
      4,
      [wean_w * 0.24, wean_w * 0.30, wean_w * 0.28, wean_w * 0.18],
      width=0.65,
  )
  mrow_h = mate_grid.height / 4.0
  page.insert_text(
      fitz.Point(mate_grid.x0 + 2, mate_grid.y0 + mrow_h * 0.72),
      "Date",
      fontsize=5.8,
      color=(0, 0, 0),
  )
  page.insert_text(
      fitz.Point(mate_grid.x0 + wean_w * 0.24 + 2, mate_grid.y0 + mrow_h * 0.62),
      "Boar / AI",
      fontsize=5.3,
      color=(0, 0, 0),
  )
  page.insert_text(
      fitz.Point(mate_grid.x0 + wean_w * 0.24 + 2, mate_grid.y0 + mrow_h * 0.90),
      "ID   Boar",
      fontsize=5.3,
      color=(0, 0, 0),
  )
  page.insert_text(
      fitz.Point(mate_grid.x0 + wean_w * 0.54 + 2, mate_grid.y0 + mrow_h * 0.72),
      "Technician",
      fontsize=5.8,
      color=(0, 0, 0),
  )
  page.insert_text(
      fitz.Point(mate_grid.x0 + wean_w * 0.82 + 2, mate_grid.y0 + mrow_h * 0.72),
      "Hour",
      fontsize=5.8,
      color=(0, 0, 0),
  )

  page.insert_text(
      fitz.Point(wean_x0 + 2, card.y1 - 1),
      "SWOV-006",
      fontsize=5.5,
      color=(0, 0, 0),
  )

  # --- DYNAMIC DATA OVERLAY (ID, PARITY, PARITY 8+ BOX, SERVICE FLAGS) ---
  if not info:
    return

  sow_id = info["sow_id"]
  parity = info["parity"]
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
      id_color = (0, 0, 1)
      highlight_color = (0, 0, 1)
    elif b_type == "landrace":
      id_color = (0, 1, 0)
      highlight_color = (0, 1, 0)

  if not highlight_color and is_high_parity_6:
    id_color = (1, 0, 0)

  if sow_id:
    page.insert_text(
        fitz.Point(id_box.x0 + 36, id_box.y0 + 15),
        sow_id,
        fontsize=12,
        color=id_color,
    )

  if parity:
    page.insert_text(
        fitz.Point(par_box.x0 + 26, par_box.y0 + 15),
        parity,
        fontsize=12,
        color=parity_color,
    )

  if is_high_parity_8:
    box_rect = fitz.Rect(
        par_box.x0 - 2, par_box.y0 - 2, par_extra.x1 + 2, par_extra.y1 + 2
    )
    page.draw_rect(box_rect, color=(1, 0, 0), width=3.5)

  if highlight_color and service_flags:
    flag_text = service_flags[0].upper()
    page.insert_text(
        fitz.Point(notes_rect.x1 - 55, notes_rect.y0 + 32),
        "*",
        fontsize=48,
        color=highlight_color,
    )
    page.insert_text(
        fitz.Point(notes_rect.x1 - 45, notes_rect.y0 + 22),
        flag_text,
        fontsize=14,
        color=highlight_color,
    )


def draw_back_page_template(page, top_zone, top_info, bottom_zone, bottom_info):
  """Draws the full back-side template and stamps ID/parity/flags for top and bottom cards."""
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
