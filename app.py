from datetime import datetime, timedelta
import gc
import io
import os
import zipfile
import fitz  # PyMuPDF
import streamlit as st

TEMPLATE_PDF_PATH = os.path.join(os.path.dirname(__file__), "Card Template.pdf")
CHUNK_INPUT_PAGES = 20  # 20 duplex sheets = ~40 cards per PDF inside the ZIP


# ==========================================
# 1. PROCESSING LOGIC WITH ZIP-CHUNKED DUPLEX
# ==========================================
def process_sow_cards_zip_bytes(pdf_bytes, chunk_pages=CHUNK_INPUT_PAGES):
  if not os.path.exists(TEMPLATE_PDF_PATH):
    raise FileNotFoundError(
        f"Missing template PDF next to app.py: {TEMPLATE_PDF_PATH}"
    )

  input_doc = fitz.open(stream=pdf_bytes, filetype="pdf")
  tmpl_doc = fitz.open(TEMPLATE_PDF_PATH)

  total_pages = len(input_doc)
  updated_count = 0
  chunk_summaries = []

  zip_buffer = io.BytesIO()

  try:
    with zipfile.ZipFile(zip_buffer, mode="w", compression=zipfile.ZIP_STORED) as zf:
      part_num = 0
      for start_page in range(0, total_pages, chunk_pages):
        end_page = min(start_page + chunk_pages, total_pages)
        part_num += 1

        output_doc = fitz.open()
        part_updated = 0

        try:
          for page_num in range(start_page, end_page):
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
                part_updated += 1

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
                part_updated += 1

            # Append the modified front page to this chunk
            output_doc.insert_pdf(
                input_doc, from_page=page_num, to_page=page_num
            )

            # --- GENERATE MATCHING BACK PAGE ---
            back_page = output_doc.new_page(
                width=page_rect.width, height=page_rect.height
            )
            draw_back_page_template(
                back_page, top_zone, top_info, bottom_zone, bottom_info, tmpl_doc
            )

          chunk_bytes = output_doc.tobytes(garbage=3, deflate=True)
          part_name = f"part_{part_num:02d}_pages_{start_page + 1}-{end_page}.pdf"
          zf.writestr(part_name, chunk_bytes)
          chunk_summaries.append((part_name, end_page - start_page, part_updated))
          del chunk_bytes
        finally:
          output_doc.close()
          gc.collect()
  finally:
    tmpl_doc.close()
    input_doc.close()
    gc.collect()

  return zip_buffer.getvalue(), updated_count, chunk_summaries


def _stamp_back_overlay(page, zone, info):
  """Stamps ID and parity into the top boxes with fine-tuned positioning, color, and notes flag."""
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

  # Determine ID color: Service flag color takes priority over red
  id_color = (0, 0, 0)
  highlight_color = None
  if breed_rects:
    _, b_type = breed_rects[0]
    if b_type == "kanto":
      id_color = (0, 0, 1)  # Blue
      highlight_color = (0, 0, 1)
    elif b_type == "landrace":
      id_color = (0, 1, 0)  # Green
      highlight_color = (0, 1, 0)

  # If no service flag color, fallback to red if parity >= 6
  if not highlight_color and is_high_parity_6:
    id_color = (1, 0, 0)

  id_point = fitz.Point(zone.x0 + 65, zone.y0 + 41)
  parity_point = fitz.Point(zone.x0 + 185, zone.y0 + 41)

  if sow_id:
    page.insert_text(id_point, sow_id, fontsize=22, color=id_color)

  if parity:
    page.insert_text(parity_point, parity, fontsize=22, color=parity_color)

  if is_high_parity_8:
    box_rect = fitz.Rect(
        zone.x0 + 56, zone.y0 + 17, zone.x0 + 212, zone.y0 + 47
    )
    page.draw_rect(box_rect, color=(1, 0, 0), width=4.5)

  if highlight_color and service_flags:
    flag_text = service_flags[0].upper()
    star_point = fitz.Point(zone.x0 + 265, zone.y0 + 92)
    text_point = fitz.Point(zone.x0 + 275, zone.y0 + 75)

    page.insert_text(star_point, "*", fontsize=80, color=highlight_color)
    page.insert_text(text_point, flag_text, fontsize=20, color=highlight_color)


def draw_back_page_template(
    page, top_zone, top_info, bottom_zone, bottom_info, tmpl_doc
):
  """Places Card Template.pdf as the back-page background, then stamps dynamic fields."""
  src_rect = tmpl_doc[0].rect
  src_mid_y = src_rect.height / 2.0

  src_top = fitz.Rect(0, 0, src_rect.width, src_mid_y)
  src_bottom = fitz.Rect(0, src_mid_y, src_rect.width, src_rect.height)

  page.show_pdf_page(top_zone, tmpl_doc, 0, clip=src_top, keep_proportion=False)
  page.show_pdf_page(
      bottom_zone, tmpl_doc, 0, clip=src_bottom, keep_proportion=False
  )

  _stamp_back_overlay(page, top_zone, top_info)
  _stamp_back_overlay(page, bottom_zone, bottom_info)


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

    # Scan past parities specifically for 2+ consecutive 'i' (induce) flags in stable 114-116 window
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
          target_date = day115 - timedelta(hours=72)
        elif diff_days in [-1, 0, 1]:
          target_date = day115 - timedelta(hours=48)
        elif diff_days in [2, 3]:
          target_date = day115 - timedelta(hours=24)
        else:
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
    "Upload your raw sow history record PDF. The app evaluates parities,"
    " flags health metrics, and exports duplex PDFs inside one ZIP."
)

chunk_pages = st.number_input(
    "Duplex sheets per PDF chunk",
    min_value=5,
    max_value=50,
    value=CHUNK_INPUT_PAGES,
    step=5,
    help="Lower values use less RAM on 1200 DPI batches.",
)

uploaded_file = st.file_uploader(
    "Choose a sow card PDF file", type=["pdf"], key="sow_upload"
)

if uploaded_file is not None:
  st.success("File uploaded successfully!")
  st.json({
      "FileName": uploaded_file.name,
      "FileSize": f"{uploaded_file.size / 1024:.2f} KB",
  })

  if st.button("Process Cards"):
    with st.spinner("Processing sow cards into chunked duplex PDFs..."):
      pdf_bytes = uploaded_file.getvalue()
      zip_bytes, count, summaries = process_sow_cards_zip_bytes(
          pdf_bytes, chunk_pages=int(chunk_pages)
      )
      st.session_state["processed_zip"] = zip_bytes
      st.session_state["processed_count"] = count
      st.session_state["processed_summaries"] = summaries
      st.session_state["processed_name"] = (
          f"duplex_{os.path.splitext(uploaded_file.name)[0]}.zip"
      )
      del pdf_bytes
      gc.collect()

if "processed_zip" in st.session_state:
  st.success(
      f"Processing complete! Flagged {st.session_state['processed_count']}"
      " qualifying card sections."
  )
  summaries = st.session_state.get("processed_summaries", [])
  if summaries:
    st.caption(
        "ZIP contents: "
        + ", ".join(f"{name} ({pages} sheets)" for name, pages, _ in summaries)
    )
  st.download_button(
      label="📥 Download Duplex ZIP",
      data=st.session_state["processed_zip"],
      file_name=st.session_state["processed_name"],
      mime="application/zip",
      key="download_processed_zip",
  )
