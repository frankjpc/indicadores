"""Panel de Administración exclusivo para el rol 'admin' (4 secciones completas)."""
from __future__ import annotations

import base64
import datetime as dt
from pathlib import Path
from typing import Any, Optional

import pandas as pd
import streamlit as st

from src.auth import (
    ROLE_ADMIN,
    current_user,
    hash_password,
    is_admin,
    verify_password,
)
from src.db import (
    DB_PATH,
    delete_custom_indicator,
    delete_overrides,
    export_backup_json,
    get_admin_user_with_hash,
    get_dashboard_config,
    get_db_backend_info,
    list_admin_users,
    list_audit_log,
    list_custom_indicators,
    list_overrides,
    restore_backup_json,
    save_dashboard_config,
    set_admin_user_active,
    upsert_admin_user,
    upsert_custom_indicator,
    upsert_override,
)
from src.email_config import (
    build_draft_eml,
    get_email_history,
    get_email_template_config,
    get_smtp_status_safe,
    list_recipients,
    remove_recipient,
    render_email_template,
    save_email_template_config,
    save_recipient,
    send_and_log_report,
)
from src.excel_parser import ParsedWorkbook
from src.metrics import (
    build_period_snapshot,
    compute_department_summary,
    compute_kpis,
    get_available_weeks_for_month,
)
from src.report_generator import build_executive_pdf, build_summary_png
from src.rules import (
    DEPT_DISPLAY_OPTIONS,
    FISCAL_MONTH_ORDER,
    clean_numeric,
    dept_display_name,
    parse_dept_filter,
)
from src.storage import (
    delete_exercise,
    list_ejercicios,
    save_uploaded_exercise,
)


@st.cache_data(ttl=180, show_spinner="Generando vista previa del reporte...")
def _cached_admin_report_assets(
    ejercicio: str,
    mes_key: str,
    sem_key: Optional[int],
    scope_code: Optional[str],
    periodo_label: str,
    scope_label: str,
    snap_sig: str,
    _wb: ParsedWorkbook,
) -> tuple[dict[str, Any], bytes, bytes]:
    """Cachea KPIs, PNG y PDF en Panel Admin para que marcar/desmarcar correos sea instantáneo."""
    _ = snap_sig
    snap = build_period_snapshot(
        _wb,
        mes=None if mes_key == "Todos" else mes_key,
        semana=sem_key,
        dept_code=scope_code,
    )
    kpis = compute_kpis(snap, prefix="Eval")
    dept_df = compute_department_summary(snap, prefix="Eval")
    png_bytes = build_summary_png(
        snapshot_df=snap,
        dept_df=dept_df,
        kpis=kpis,
        ejercicio=_wb.ejercicio,
        periodo_label=periodo_label,
        dept_label=scope_label,
    )
    pdf_bytes = build_executive_pdf(
        snapshot_df=snap,
        dept_df=dept_df,
        kpis=kpis,
        ejercicio=_wb.ejercicio,
        periodo_label=periodo_label,
        dept_label=scope_label,
        summary_png_bytes=png_bytes,
    )
    return kpis, png_bytes, pdf_bytes


def render_admin_panel(
    wb: ParsedWorkbook,
    mes_selected: str,
    sem_selected: Optional[int],
    default_dept_display: str = "Todos",
    db_path: Path = DB_PATH,
) -> None:
    """Renderiza el Panel de Administración (protegido estrictamente por rol admin)."""
    if not is_admin():
        st.error("Acceso restringido. Esta sección es exclusiva para administradores autenticados.")
        return

    usuario = current_user() or "admin"

    admin_sections = [
        "A. Gestión de Indicadores",
        "B. Correos y Envíos",
        "C. Configuración y Excel",
        "D. Usuarios, Auditoría y Respaldos",
    ]
    active_section = st.segmented_control(
        "Sección de Administración",
        options=admin_sections,
        default=admin_sections[0],
        label_visibility="collapsed",
        key="adm_active_section",
    ) or admin_sections[0]

    st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)

    if active_section == admin_sections[0]:
        _render_section_indicators(wb, mes_selected, sem_selected, usuario, db_path)
    elif active_section == admin_sections[1]:
        _render_section_emails(wb, mes_selected, sem_selected, default_dept_display, usuario, db_path)
    elif active_section == admin_sections[2]:
        _render_section_config_and_excel(wb, usuario, db_path)
    else:
        _render_section_users_audit_backup(usuario, db_path)


# ==============================================================================
# SECCIÓN A: GESTIÓN Y EDICIÓN DE INDICADORES (OVERRIDES SIN DAÑAR EL EXCEL)
# ==============================================================================


def _render_section_indicators(
    wb: ParsedWorkbook,
    mes_selected: str,
    sem_selected: Optional[int],
    usuario: str,
    db_path: Path,
) -> None:
    st.markdown("#### Gestión y Edición de Indicadores")

    f1, f2, f3 = st.columns([1.4, 1.1, 1.1], gap="small")
    with f1:
        search_txt = st.text_input("Buscar indicador", placeholder="Ej. Frescura, Tiempo de Atención...", key="adm_ind_search")
    with f2:
        dept_flt = st.selectbox("Filtrar por Coordinación", options=["Todas", "AyT", "COL", "MEI"], key="adm_ind_dept")
    with f3:
        horizonte = st.selectbox(
            "Horizonte de Meta/Real a editar",
            options=["Semanal", "Mensual", "Anual"],
            index=0 if sem_selected is not None else (1 if mes_selected != "Todos" else 2),
            key="adm_ind_horizonte",
        )

    # Determinar clave de período para guardar overrides
    if horizonte == "Semanal":
        p_tipo = "semanal"
        p_val = str(sem_selected if sem_selected is not None else (wb.tablero_sem_ref or 40))
        prefix = "Sem"
        st.info(f"Editando valores de **Semana {p_val}** del ejercicio **{wb.ejercicio}**.")
    elif horizonte == "Mensual":
        p_tipo = "mensual"
        p_val = mes_selected if mes_selected != "Todos" else wb.tablero_mes_ref
        prefix = "Mes"
        st.info(f"Editando valores del mes **{p_val}** del ejercicio **{wb.ejercicio}**.")
    else:
        p_tipo = "anual"
        p_val = "anual"
        prefix = "Anual"
        st.info(f"Editando valores **Acumulados Anuales** del ejercicio **{wb.ejercicio}**.")

    snap = build_period_snapshot(
        wb,
        mes=None if mes_selected == "Todos" else mes_selected,
        semana=int(p_val) if horizonte == "Semanal" else sem_selected,
        dept_code=None if dept_flt == "Todas" else dept_flt,
        active_only=False,
    )
    if search_txt.strip() and not snap.empty:
        snap = snap[snap["Indicador"].str.contains(search_txt.strip(), case=False, na=False)]

    if snap.empty:
        st.warning("No se encontraron indicadores con ese filtro.")
    else:
        edit_df = pd.DataFrame(
            {
                "Indicador": snap["Indicador"].tolist(),
                "Origen": ["Editado" if b else "Excel" for b in snap["Editado_Manual"]],
                "Area_Code": snap["Area_Code"].tolist(),
                "UM": snap["UM"].tolist(),
                "Tipo": snap["Tipo"].tolist(),
                "Activo": ["Si"] * len(snap),
                "GDD": snap["GDD"].tolist(),
                "Meta": [clean_numeric(v) for v in snap[f"{prefix}_Meta"]],
                "Real": [clean_numeric(v) for v in snap[f"{prefix}_Real"]],
                "% Cump.": [
                    round(float(v), 1) if pd.notna(v) else None
                    for v in snap[f"{prefix}_Cumplimiento_Pct"]
                ],
                "Estado": snap[f"{prefix}_Estado"].tolist(),
                "Responsables": snap["Responsables"].tolist(),
                "Observaciones": snap["Observaciones"].tolist(),
            }
        )
        # Sincronizar Activo real desde tablero_df
        activo_map = (
            dict(zip(wb.tablero_df["Indicador"], wb.tablero_df["Activo"]))
            if not wb.tablero_df.empty
            else {}
        )
        edit_df["Activo"] = [activo_map.get(i, "Si") for i in edit_df["Indicador"]]

        edited = st.data_editor(
            edit_df,
            width="stretch",
            hide_index=True,
            disabled=["Indicador", "Origen", "% Cump.", "Estado"],
            column_config={
                "Area_Code": st.column_config.SelectboxColumn("Coordinación", options=["AyT", "COL", "MEI"]),
                "Tipo": st.column_config.SelectboxColumn("Tipo", options=["Directo", "Indirecto"]),
                "Activo": st.column_config.SelectboxColumn("Activo", options=["Si", "No"]),
                "GDD": st.column_config.SelectboxColumn("GDD", options=["Si", "No"]),
                "Meta": st.column_config.NumberColumn("Meta", format="%.4f"),
                "Real": st.column_config.NumberColumn("Real", format="%.4f"),
                "% Cump.": st.column_config.NumberColumn("% Cump.", format="%.1f%%"),
            },
            key=f"adm_data_editor_{wb.ejercicio}_{p_tipo}_{p_val}",
        )

        nota_cambio = st.text_input(
            "Nota de auditoría opcional (motivo de la edición)",
            placeholder="Ej. Corrección de cierre semanal reportada por planta",
            key="adm_override_nota",
        )

        b1, b2, b3 = st.columns([1.3, 1.3, 1.4], gap="small")
        with b1:
            if st.button("Guardar Cambios (Overrides)", type="primary", width="stretch", key="adm_save_overrides_btn"):
                changes = 0
                for idx in range(len(edit_df)):
                    orig = edit_df.iloc[idx]
                    mod = edited.iloc[idx]
                    ind = str(orig["Indicador"])

                    for meta_field in ("Area_Code", "UM", "Tipo", "Activo", "GDD", "Responsables", "Observaciones"):
                        if str(orig[meta_field]) != str(mod[meta_field]):
                            upsert_override(
                                ejercicio=wb.ejercicio,
                                indicador=ind,
                                periodo_tipo="metadata",
                                periodo_valor="",
                                campo=meta_field,
                                valor_nuevo=mod[meta_field],
                                usuario=usuario,
                                nota=nota_cambio,
                                db_path=db_path,
                            )
                            changes += 1

                    for num_field in ("Meta", "Real"):
                        v_orig = clean_numeric(orig[num_field])
                        v_mod = clean_numeric(mod[num_field])
                        if v_orig != v_mod:
                            upsert_override(
                                ejercicio=wb.ejercicio,
                                indicador=ind,
                                periodo_tipo=p_tipo,
                                periodo_valor=p_val,
                                campo=num_field,
                                valor_nuevo="" if v_mod is None else v_mod,
                                usuario=usuario,
                                nota=nota_cambio,
                                db_path=db_path,
                            )
                            changes += 1

                if changes > 0:
                    st.cache_data.clear()
                    st.success(f"Se guardaron {changes} cambio(s) como overrides en SQLite.")
                    st.rerun()
                else:
                    st.info("No se detectaron modificaciones respecto a los valores actuales.")

        with b2:
            active_ovs = list_overrides(ejercicio=wb.ejercicio, db_path=db_path)
            ov_inds = sorted({o["indicador"] for o in active_ovs})
            if ov_inds:
                rev_ind = st.selectbox("Indicador con overrides", options=ov_inds, key="adm_rev_ind_sel", label_visibility="collapsed")
                if st.button("Revertir indicador al Excel", width="stretch", key="adm_rev_ind_btn"):
                    n = delete_overrides(ejercicio=wb.ejercicio, indicador=rev_ind, usuario=usuario, db_path=db_path)
                    st.cache_data.clear()
                    st.success(f"Se revirtieron {n} override(s) de '{rev_ind}' al valor original del Excel.")
                    st.rerun()
            else:
                st.caption("Sin overrides individuales activos en este ejercicio.")

        with b3:
            if active_ovs:
                if st.button(
                    f"Revertir TODOS al Excel ({len(active_ovs)})",
                    width="stretch",
                    key="adm_rev_all_btn",
                ):
                    n = delete_overrides(ejercicio=wb.ejercicio, usuario=usuario, db_path=db_path)
                    st.cache_data.clear()
                    st.success(f"Se revirtieron todos los overrides ({n}) al archivo Excel original.")
                    st.rerun()

    st.divider()
    c_add, c_hide = st.columns(2, gap="medium")

    with c_add:
        with st.expander("Agregar nuevo indicador personalizado", expanded=False):
            with st.form("adm_new_ind_form", clear_on_submit=True):
                n_ind = st.text_input("Nombre del indicador *")
                nc1, nc2, nc3 = st.columns(3)
                with nc1:
                    n_area = st.selectbox("Coordinación", options=["AyT", "COL", "MEI"])
                with nc2:
                    n_um = st.text_input("Unidad (UM)", value="%")
                with nc3:
                    n_tipo = st.selectbox("Tipo", options=["Directo", "Indirecto"])
                nc4, nc5 = st.columns(2)
                with nc4:
                    n_meta = st.number_input("Meta general (opcional)", value=0.95, format="%.4f")
                with nc5:
                    n_gdd = st.selectbox("Gestión de Desempeño", options=["Si", "No"])
                n_resp = st.text_input("Responsable(s)")
                n_obs = st.text_input("Observaciones / Regla de cierre")
                if st.form_submit_button("Crear Indicador", type="primary"):
                    if n_ind.strip():
                        upsert_custom_indicator(
                            ejercicio=wb.ejercicio,
                            indicador=n_ind.strip(),
                            area_code=n_area,
                            um=n_um.strip() or "%",
                            tipo=n_tipo,
                            gdd=n_gdd,
                            responsables=n_resp,
                            observaciones=n_obs,
                            meta_general=n_meta,
                            oculto=False,
                            es_nuevo=True,
                            usuario=usuario,
                            db_path=db_path,
                        )
                        st.cache_data.clear()
                        st.success(f"Indicador '{n_ind}' agregado al ejercicio {wb.ejercicio}.")
                        st.rerun()
                    else:
                        st.error("Indica un nombre para el indicador.")

    with c_hide:
        with st.expander("Ocultar / Restaurar indicadores", expanded=False):
            all_visible = wb.tablero_df["Indicador"].tolist() if not wb.tablero_df.empty else []
            if all_visible:
                to_hide = st.selectbox("Ocultar indicador del tablero", options=all_visible, key="adm_hide_sel")
                if st.button("Ocultar indicador", key="adm_hide_btn"):
                    upsert_custom_indicator(
                        ejercicio=wb.ejercicio,
                        indicador=to_hide,
                        area_code="AyT",
                        um="%",
                        tipo="Directo",
                        oculto=True,
                        es_nuevo=False,
                        usuario=usuario,
                        db_path=db_path,
                    )
                    st.cache_data.clear()
                    st.success(f"'{to_hide}' fue ocultado del tablero público.")
                    st.rerun()

            customs = list_custom_indicators(ejercicio=wb.ejercicio, db_path=db_path)
            hidden_list = [c for c in customs if c.get("oculto")]
            if hidden_list:
                st.markdown("**Indicadores actualmente ocultos:**")
                for h in hidden_list:
                    hc1, hc2 = st.columns([2.5, 1.0])
                    with hc1:
                        st.write(h["indicador"])
                    with hc2:
                        if st.button("Restaurar", key=f"adm_unhide_{h['indicador']}", width="stretch"):
                            delete_custom_indicator(wb.ejercicio, h["indicador"], usuario=usuario, db_path=db_path)
                            st.cache_data.clear()
                            st.rerun()


# ==============================================================================
# SECCIÓN B: GESTIÓN DE CORREOS, DESTINATARIOS E HISTORIAL (EXCLUSIVO ADMIN)
# ==============================================================================


def _render_section_emails(
    wb: ParsedWorkbook,
    mes_selected: str,
    sem_selected: Optional[int],
    default_dept_display: str,
    usuario: str,
    db_path: Path,
) -> None:
    st.markdown("#### Gestión de Correos, Destinatarios y Envíos")

    smtp_status = get_smtp_status_safe()
    if not smtp_status["configured"]:
        st.warning(
            "El envío de correos aún no está configurado en los secretos del servidor."
        )

    tpl = get_email_template_config(db_path=db_path)

    # 1) Plantilla editable del correo
    with st.expander("Plantilla y Opciones de Correo", expanded=False):
        with st.form("adm_email_tpl_form"):
            st.caption("Variables disponibles: `{ejercicio}`, `{mes}`, `{semana}`, `{periodo}`, `{coordinacion}`")
            asunto_tpl = st.text_input("Asunto predeterminado", value=tpl["asunto_tpl"])
            intro_tpl = st.text_area("Mensaje introductorio", value=tpl["intro_tpl"], height=85)
            tc1, tc2 = st.columns(2)
            with tc1:
                firma = st.text_input("Pie de firma", value=tpl["firma"])
            with tc2:
                pub_url = st.text_input(
                    "URL pública del tablero (APP_PUBLIC_URL)",
                    value=tpl["app_public_url"],
                    placeholder="https://tu-app.streamlit.app",
                )
            tc3, tc4 = st.columns(2)
            with tc3:
                inc_png = st.checkbox("Incrustar imagen resumen PNG en el correo", value=tpl["incluir_png"])
            with tc4:
                inc_pdf = st.checkbox("Adjuntar reporte ejecutivo en PDF", value=tpl["incluir_pdf"])
            if st.form_submit_button("Guardar Plantilla de Correo", type="primary"):
                save_email_template_config(
                    asunto_tpl=asunto_tpl,
                    intro_tpl=intro_tpl,
                    firma=firma,
                    app_public_url=pub_url,
                    incluir_png=inc_png,
                    incluir_pdf=inc_pdf,
                    usuario=usuario,
                    db_path=db_path,
                )
                st.success("Plantilla de correo actualizada en SQLite.")
                st.rerun()

    # 2) Selector de alcance + Envío + Vista previa PNG
    default_idx = (
        DEPT_DISPLAY_OPTIONS.index(default_dept_display)
        if default_dept_display in DEPT_DISPLAY_OPTIONS
        else 0
    )
    scope_display = st.selectbox(
        "Alcance del Reporte a Enviar",
        options=DEPT_DISPLAY_OPTIONS,
        index=default_idx,
        key="adm_mail_scope",
    )
    scope_code = parse_dept_filter(scope_display)
    scope_label = dept_display_name(scope_code) if scope_code else "General (Todas las Coordinaciones)"

    periodo_parts = []
    if mes_selected and mes_selected != "Todos":
        periodo_parts.append(mes_selected)
    if sem_selected is not None:
        periodo_parts.append(f"Sem {sem_selected}")
    periodo_label = " · ".join(periodo_parts) if periodo_parts else "Acumulado del Ejercicio"

    snap_sig = f"{len(wb.tablero_df)}:{len(wb.weekly_df)}:{len(wb.monthly_df)}"
    kpis, png_bytes, pdf_bytes = _cached_admin_report_assets(
        ejercicio=wb.ejercicio,
        mes_key=mes_selected,
        sem_key=sem_selected,
        scope_code=scope_code,
        periodo_label=periodo_label,
        scope_label=scope_label,
        snap_sig=snap_sig,
        _wb=wb,
    )
    slug_dept = scope_code or "General"
    slug_ej = wb.ejercicio.replace(" ", "")
    pdf_filename = f"Reporte_Indicadores_{slug_dept}.pdf"

    col_left, col_right = st.columns([1.05, 1.15], gap="large")
    with col_left:
        with st.container(border=True):
            st.markdown("###### Vista Previa del Resumen Ejecutivo (PNG)")
            st.image(png_bytes, width="stretch")
            d1, d2 = st.columns(2)
            with d1:
                st.download_button(
                    "Descargar PDF",
                    data=pdf_bytes,
                    file_name=pdf_filename,
                    mime="application/pdf",
                    width="stretch",
                    key="adm_dl_pdf",
                )
            with d2:
                st.download_button(
                    "Descargar PNG",
                    data=png_bytes,
                    file_name=f"Resumen_{slug_dept}_{slug_ej}.png",
                    mime="image/png",
                    width="stretch",
                    key="adm_dl_png",
                )

    with col_right:
        with st.container(border=True):
            st.markdown("###### Destinatarios y Envío")
            recipients = list_recipients(only_active=True, db_path=db_path)

            sel_c1, sel_c2 = st.columns(2)
            with sel_c1:
                if st.button("Seleccionar todos", key="adm_sel_all_rec", width="stretch"):
                    for r in recipients:
                        st.session_state[f"adm_rec_chk_{r['id']}"] = True
                    st.rerun()
            with sel_c2:
                if st.button("Desmarcar todos", key="adm_unsel_all_rec", width="stretch"):
                    for r in recipients:
                        st.session_state[f"adm_rec_chk_{r['id']}"] = False
                    st.rerun()

            selected_emails: list[str] = []
            for rec in recipients:
                chk_key = f"adm_rec_chk_{rec['id']}"
                if chk_key not in st.session_state:
                    st.session_state[chk_key] = bool(rec.get("enviar_por_defecto", True)) and (
                        scope_code is None or rec.get("departamento", "Todas") in {"Todos", "Todas", scope_code}
                    )
                if st.checkbox(
                    f"{rec['nombre']} ({rec['cargo']}) — `{rec['email']}`",
                    key=chk_key,
                ):
                    selected_emails.append(rec["email"])

            extra_raw = st.text_input("Correos adicionales (coma)", key="adm_extra_emails")
            if extra_raw.strip():
                selected_emails.extend([e.strip() for e in extra_raw.split(",") if e.strip()])

            rendered_subject = render_email_template(
                tpl["asunto_tpl"], wb.ejercicio, mes_selected, sem_selected, periodo_label, scope_label
            )
            rendered_intro = render_email_template(
                tpl["intro_tpl"], wb.ejercicio, mes_selected, sem_selected, periodo_label, scope_label
            )
            subject = st.text_input("Asunto", value=rendered_subject, key="adm_mail_subject")
            intro_text = st.text_area("Mensaje", value=rendered_intro, height=85, key="adm_mail_intro")

            send_feedback: Optional[tuple[bool, str]] = None
            sb1, sb2, sb3 = st.columns(3, gap="small")
            with sb1:
                if st.button("Enviar Reporte", type="primary", width="stretch", key="adm_send_btn"):
                    send_feedback = send_and_log_report(
                        to_emails=selected_emails,
                        subject=subject,
                        intro_text=intro_text,
                        kpis=kpis,
                        ejercicio=wb.ejercicio,
                        periodo_label=periodo_label,
                        dept_label=scope_label,
                        usuario=usuario,
                        summary_png_bytes=png_bytes,
                        pdf_bytes=pdf_bytes,
                        pdf_filename=pdf_filename,
                        db_path=db_path,
                    )
            with sb2:
                test_email = smtp_status.get("email_from") or ""
                if st.button("Envío de Prueba", width="stretch", key="adm_test_send_btn"):
                    if not test_email:
                        send_feedback = (False, "Configura EMAIL_FROM / SMTP_USER en secrets.toml para enviar pruebas.")
                    else:
                        send_feedback = send_and_log_report(
                            to_emails=[test_email],
                            subject=f"[PRUEBA] {subject}",
                            intro_text=intro_text,
                            kpis=kpis,
                            ejercicio=wb.ejercicio,
                            periodo_label=periodo_label,
                            dept_label=scope_label,
                            usuario=usuario,
                            summary_png_bytes=png_bytes,
                            pdf_bytes=pdf_bytes,
                            pdf_filename=pdf_filename,
                            db_path=db_path,
                        )
            with sb3:
                eml_bytes = build_draft_eml(
                    to_emails=selected_emails,
                    subject=subject,
                    intro_text=intro_text,
                    kpis=kpis,
                    ejercicio=wb.ejercicio,
                    periodo_label=periodo_label,
                    dept_label=scope_label,
                    summary_png_bytes=png_bytes,
                    pdf_bytes=pdf_bytes,
                    pdf_filename=pdf_filename,
                    db_path=db_path,
                )
                st.download_button(
                    "Borrador (.eml)",
                    data=eml_bytes,
                    file_name=f"Borrador_{slug_dept}_{slug_ej}.eml",
                    mime="message/rfc822",
                    width="stretch",
                    key="adm_dl_eml",
                )
            if send_feedback is not None:
                (st.success if send_feedback[0] else st.error)(send_feedback[1])

    # 3) CRUD de Destinatarios
    with st.expander("Administrar Directorio de Destinatarios", expanded=False):
        with st.form("adm_add_rec_form", clear_on_submit=True):
            rc1, rc2, rc3, rc4 = st.columns([1.3, 1.1, 0.8, 1.5])
            with rc1:
                rn = st.text_input("Nombre / Área")
            with rc2:
                rc = st.text_input("Cargo")
            with rc3:
                rd = st.selectbox("Coordinación", options=["Todas", "AyT", "COL", "MEI"])
            with rc4:
                re_mail = st.text_input("Email")
            r_def = st.checkbox("Marcar por defecto al enviar", value=True)
            if st.form_submit_button("Guardar Destinatario", type="primary"):
                if rn.strip() and "@" in re_mail:
                    save_recipient(
                        nombre=rn,
                        cargo=rc or "Contacto",
                        departamento=rd,
                        email=re_mail,
                        enviar_por_defecto=r_def,
                        activo=True,
                        usuario=usuario,
                        db_path=db_path,
                    )
                    st.success(f"Destinatario '{rn}' guardado.")
                    st.rerun()
                else:
                    st.error("Ingresa un nombre y un correo electrónico válido.")

        all_recs = list_recipients(only_active=False, db_path=db_path)
        for rec in all_recs:
            c1, c2, c3, c4 = st.columns([1.8, 1.6, 0.8, 0.8])
            with c1:
                st.write(f"**{rec['nombre']}** ({rec['cargo']})")
            with c2:
                st.code(rec["email"], language=None)
            with c3:
                st.caption(f"Coordinación: {rec['departamento']}")
            with c4:
                if st.button("Eliminar", key=f"adm_del_rec_{rec['id']}", width="stretch"):
                    remove_recipient(rec["id"], usuario=usuario, db_path=db_path)
                    st.rerun()

    # 4) Historial de Envíos
    with st.expander("Historial de Envíos", expanded=True):
        est_flt = st.selectbox("Filtrar estado", options=["Todos", "OK", "ERROR"], key="adm_hist_est")
        hist = get_email_history(estado=est_flt, limit=100, db_path=db_path)
        if not hist:
            st.info("Aún no se han registrado envíos de correo.")
        else:
            st.dataframe(pd.DataFrame(hist), width="stretch", hide_index=True, height=260)


# ==============================================================================
# SECCIÓN C: CONFIGURACIÓN GENERAL DEL DASHBOARD Y CARGA DE EXCEL
# ==============================================================================


def _render_section_config_and_excel(
    wb: ParsedWorkbook,
    usuario: str,
    db_path: Path,
) -> None:
    cfg = get_dashboard_config(db_path=db_path)
    ejercicios_list = list_ejercicios()
    ej_names = [e["ejercicio"] for e in ejercicios_list]

    st.markdown("#### Identidad, Semáforo y Visibilidad para Lectores")
    with st.form("adm_general_cfg_form"):
        g1, g2 = st.columns(2)
        with g1:
            titulo = st.text_input("Título principal", value=cfg["titulo_principal"])
            org = st.text_input("Nombre de la organización", value=cfg["organizacion"])
        with g2:
            subtitulo = st.text_input("Subtítulo del tablero", value=cfg["subtitulo"])
            logo_file = st.file_uploader("Subir / reemplazar logo (PNG/JPG)", type=["png", "jpg", "jpeg"])

        u1, u2 = st.columns(2)
        with u1:
            umb_verde = st.number_input("Umbral Verde — En Meta (%)", min_value=50.0, max_value=150.0, value=float(cfg["umbral_verde"]), step=1.0)
        with u2:
            umb_amarillo = st.number_input("Umbral Amarillo — Alerta (%)", min_value=10.0, max_value=100.0, value=float(cfg["umbral_amarillo"]), step=1.0)

        st.markdown("**Visibilidad y permisos para el rol Lector (`viewer`):**")
        v1, v2, v3, v4 = st.columns(4)
        with v1:
            show_comp = st.checkbox("Comparativa interanual", value=bool(cfg["mostrar_comparativa"]))
        with v2:
            show_acum = st.checkbox("Columna acumulados", value=bool(cfg["mostrar_acumulados"]))
        with v3:
            allow_pdf = st.checkbox("Descarga pública PDF", value=bool(cfg["permitir_pdf_publico"]))
        with v4:
            allow_csv = st.checkbox("Descarga pública CSV", value=bool(cfg["permitir_csv_publico"]))

        st.markdown("**Período inicial predeterminado para Lectores:**")
        p1, p2, p3, p4 = st.columns([1.2, 1.0, 1.0, 1.0])
        with p1:
            modo_def = st.selectbox(
                "Modo de vista inicial",
                options=["ultimo_con_datos", "manual"],
                format_func=lambda x: "Última semana con datos" if x == "ultimo_con_datos" else "Fijar manualmente",
                index=0 if cfg["periodo_default_modo"] == "ultimo_con_datos" else 1,
            )
        with p2:
            ej_def = st.selectbox(
                "Ejercicio predeterminado",
                options=ej_names or [wb.ejercicio],
                index=ej_names.index(cfg["periodo_default_ejercicio"])
                if cfg["periodo_default_ejercicio"] in ej_names
                else 0,
            )
        with p3:
            mes_opts = ["Todos"] + FISCAL_MONTH_ORDER
            mes_def = st.selectbox(
                "Mes predeterminado",
                options=mes_opts,
                index=mes_opts.index(cfg["periodo_default_mes"]) if cfg["periodo_default_mes"] in mes_opts else 0,
            )
        with p4:
            weeks_df = get_available_weeks_for_month(wb, None if mes_def == "Todos" else mes_def)
            sem_opts = ["Todas"] + (weeks_df["Semana_Label"].tolist() if not weeks_df.empty else [])
            sem_def = st.selectbox(
                "Semana predeterminada",
                options=sem_opts,
                index=sem_opts.index(cfg["periodo_default_semana"]) if cfg["periodo_default_semana"] in sem_opts else 0,
            )

        if st.form_submit_button("Guardar Configuración General", type="primary"):
            updates: dict[str, Any] = {
                "titulo_principal": titulo.strip(),
                "subtitulo": subtitulo.strip(),
                "organizacion": org.strip(),
                "umbral_verde": float(umb_verde),
                "umbral_amarillo": float(umb_amarillo),
                "mostrar_comparativa": bool(show_comp),
                "mostrar_acumulados": bool(show_acum),
                "permitir_pdf_publico": bool(allow_pdf),
                "permitir_csv_publico": bool(allow_csv),
                "periodo_default_modo": modo_def,
                "periodo_default_ejercicio": ej_def,
                "periodo_default_mes": mes_def,
                "periodo_default_semana": sem_def,
            }
            if logo_file is not None:
                b64 = base64.b64encode(logo_file.getvalue()).decode("ascii")
                mime = "image/png" if logo_file.name.lower().endswith(".png") else "image/jpeg"
                updates["logo_base64"] = f"data:{mime};base64,{b64}"
            save_dashboard_config(updates, usuario=usuario, db_path=db_path)
            st.cache_data.clear()
            st.success("Configuración guardada y aplicada al tablero.")
            st.rerun()

    st.divider()
    st.markdown("#### Gestor de Archivos Excel / Ejercicios Fiscales")

    up_c1, up_c2 = st.columns([1.4, 1.0], gap="medium")
    with up_c1:
        up_file = st.file_uploader("Subir nuevo archivo Excel (.xlsx)", type=["xlsx"], key="adm_xlsx_upload")
        ej_override = st.text_input(
            "Ejercicio Fiscal (opcional — se autodetecta si lo dejas vacío)",
            placeholder="Ej. 2026 - 2027 o 2025 - 2026",
            key="adm_xlsx_ej_override",
        )
        ov_policy = st.radio(
            "Al cargar este Excel, ¿qué hacer con los overrides existentes?",
            options=[
                "Mantener todos los overrides de configuración y metas",
                "Limpiar overrides de valores Reales (conservar configuración/metas)",
                "Limpiar TODOS los overrides de este ejercicio",
            ],
            key="adm_xlsx_ov_policy",
        )
        if st.button("Procesar y Guardar Archivo Excel", type="primary", key="adm_process_xlsx_btn"):
            if up_file is None:
                st.error("Selecciona primero un archivo `.xlsx`.")
            else:
                try:
                    entry, parsed = save_uploaded_exercise(
                        up_file.getvalue(),
                        up_file.name,
                        ejercicio_override=ej_override.strip() or None,
                    )
                    if "valores Reales" in ov_policy:
                        delete_overrides(
                            ejercicio=entry["ejercicio"],
                            campo="Real",
                            usuario=usuario,
                            db_path=db_path,
                        )
                    elif "TODOS" in ov_policy:
                        delete_overrides(
                            ejercicio=entry["ejercicio"],
                            usuario=usuario,
                            db_path=db_path,
                        )
                    st.cache_data.clear()
                    st.success(
                        f"Ejercicio **{entry['ejercicio']}** cargado correctamente "
                        f"({entry['indicadores_count']} indicadores)."
                    )
                    st.rerun()
                except Exception as exc:
                    st.error(f"No se pudo procesar el archivo Excel: {exc}")

    with up_c2:
        st.markdown("**Ejercicios almacenados actualmente:**")
        principal_ej = cfg.get("ejercicio_principal") or (ej_names[0] if ej_names else "")
        for ej in ejercicios_list:
            with st.container(border=True):
                is_main = ej["ejercicio"] == principal_ej
                badge = " ⭐ Principal" if is_main else ""
                st.markdown(f"**{ej['ejercicio']}**{badge}")
                st.caption(
                    f"{ej['indicadores_count']} ind. · {ej['semanas_count']} sem. · Act. {ej['updated_at']}"
                )
                eb1, eb2, eb3 = st.columns(3, gap="small")
                with eb1:
                    if not is_main and st.button("Fijar principal", key=f"adm_main_ej_{ej['ejercicio']}", width="stretch"):
                        save_dashboard_config(
                            {"ejercicio_principal": ej["ejercicio"]}, usuario=usuario, db_path=db_path
                        )
                        st.rerun()
                with eb2:
                    fpath = Path(ej["file_path"])
                    if fpath.exists():
                        st.download_button(
                            "Descargar",
                            data=fpath.read_bytes(),
                            file_name=ej.get("original_name", fpath.name),
                            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                            key=f"adm_dl_ej_{ej['ejercicio']}",
                            width="stretch",
                        )
                with eb3:
                    if len(ejercicios_list) > 1:
                        if st.button("Eliminar", key=f"adm_del_ej_{ej['ejercicio']}", width="stretch"):
                            delete_exercise(ej["ejercicio"])
                            st.cache_data.clear()
                            st.rerun()


# ==============================================================================
# SECCIÓN D: USUARIOS ADMIN, AUDITORÍA Y RESPALDOS
# ==============================================================================


def _render_section_users_audit_backup(usuario: str, db_path: Path) -> None:
    st.markdown("#### Usuarios Administradores")
    u_col1, u_col2 = st.columns(2, gap="medium")

    with u_col1:
        with st.container(border=True):
            st.markdown("###### Cambiar mi contraseña")
            with st.form("adm_change_own_pwd", clear_on_submit=True):
                cur_pwd = st.text_input("Contraseña actual", type="password")
                new_pwd = st.text_input("Nueva contraseña (mín. 8 caracteres)", type="password")
                conf_pwd = st.text_input("Confirmar nueva contraseña", type="password")
                if st.form_submit_button("Actualizar Contraseña", type="primary"):
                    row = get_admin_user_with_hash(usuario, db_path=db_path)
                    if not row or not verify_password(cur_pwd, row["password_hash"]):
                        st.error("La contraseña actual no es correcta.")
                    elif len(new_pwd) < 8:
                        st.error("La nueva contraseña debe tener al menos 8 caracteres.")
                    elif new_pwd != conf_pwd:
                        st.error("Las contraseñas nuevas no coinciden.")
                    else:
                        upsert_admin_user(
                            usuario=usuario,
                            nombre=row["nombre"],
                            password_hash=hash_password(new_pwd),
                            rol=ROLE_ADMIN,
                            activo=True,
                            actor=usuario,
                            db_path=db_path,
                        )
                        st.success("Contraseña actualizada correctamente.")

    with u_col2:
        with st.container(border=True):
            st.markdown("###### Agregar nuevo administrador")
            with st.form("adm_add_user_form", clear_on_submit=True):
                nu_user = st.text_input("Usuario o correo")
                nu_name = st.text_input("Nombre completo")
                nu_pwd = st.text_input("Contraseña inicial (mín. 8 caracteres)", type="password")
                if st.form_submit_button("Crear Administrador", type="primary"):
                    if not nu_user.strip() or not nu_name.strip() or len(nu_pwd) < 8:
                        st.error("Completa usuario, nombre y una contraseña de al menos 8 caracteres.")
                    else:
                        upsert_admin_user(
                            usuario=nu_user.strip().lower(),
                            nombre=nu_name.strip(),
                            password_hash=hash_password(nu_pwd),
                            rol=ROLE_ADMIN,
                            activo=True,
                            actor=usuario,
                            db_path=db_path,
                        )
                        st.success(f"Administrador '{nu_user.strip().lower()}' creado.")
                        st.rerun()

    admins = list_admin_users(db_path=db_path)
    if admins:
        st.markdown("**Administradores registrados:**")
        for adm in admins:
            ac1, ac2, ac3, ac4 = st.columns([1.4, 1.5, 0.9, 1.0])
            with ac1:
                st.write(f"`{adm['usuario']}`")
            with ac2:
                st.write(adm["nombre"])
            with ac3:
                st.caption("Activo" if adm["activo"] else "Inactivo")
            with ac4:
                if adm["usuario"].lower() != usuario.lower():
                    lbl = "Desactivar" if adm["activo"] else "Activar"
                    if st.button(lbl, key=f"adm_toggle_usr_{adm['usuario']}", width="stretch"):
                        set_admin_user_active(adm["usuario"], not adm["activo"], actor=usuario, db_path=db_path)
                        st.rerun()
                else:
                    st.caption("(Sesión actual)")

    st.divider()
    st.markdown("#### Bitácora de Auditoría")
    af1, af2, af3 = st.columns([1.2, 1.2, 1.0])
    all_logs = list_audit_log(limit=300, db_path=db_path)
    mod_opts = ["Todos"] + sorted({r["modulo"] for r in all_logs})
    usr_opts = ["Todos"] + sorted({r["usuario"] for r in all_logs})
    with af1:
        mod_flt = st.selectbox("Módulo", options=mod_opts, key="adm_audit_mod")
    with af2:
        usr_flt = st.selectbox("Usuario", options=usr_opts, key="adm_audit_usr")
    filtered_logs = list_audit_log(modulo=mod_flt, usuario=usr_flt, limit=250, db_path=db_path)
    logs_df = pd.DataFrame(filtered_logs) if filtered_logs else pd.DataFrame()
    with af3:
        st.markdown("<div style='height:27px;'></div>", unsafe_allow_html=True)
        if not logs_df.empty:
            st.download_button(
                "Descargar Auditoría (CSV)",
                data=logs_df.to_csv(index=False).encode("utf-8-sig"),
                file_name=f"auditoria_{dt.datetime.now().strftime('%Y%m%d_%H%M')}.csv",
                mime="text/csv",
                width="stretch",
                key="adm_dl_audit_csv",
            )
    if logs_df.empty:
        st.info("Sin registros de auditoría para este filtro.")
    else:
        st.dataframe(logs_df, width="stretch", hide_index=True, height=260)

    st.divider()
    st.markdown("#### Respaldo y Restauración de Configuración")
    bk1, bk2 = st.columns(2, gap="medium")
    with bk1:
        if st.session_state.get("adm_backup_ready"):
            backup_str = export_backup_json(db_path=db_path)
            st.download_button(
                "Descargar Respaldo Completo (.json)",
                data=backup_str.encode("utf-8"),
                file_name=f"respaldo_tablero_{dt.datetime.now().strftime('%Y%m%d_%H%M')}.json",
                mime="application/json",
                type="primary",
                width="stretch",
                key="adm_export_backup_btn",
            )
        else:
            if st.button("Preparar Respaldo Completo (.json)", type="primary", width="stretch", key="adm_prep_backup_btn"):
                st.session_state["adm_backup_ready"] = True
                st.rerun()
    with bk2:
        up_bk = st.file_uploader("Restaurar respaldo (.json)", type=["json"], key="adm_restore_backup_file")
        if up_bk is not None and st.button("Restaurar Ahora", key="adm_restore_backup_btn", width="stretch"):
            try:
                counts = restore_backup_json(up_bk.getvalue().decode("utf-8"), usuario=usuario, db_path=db_path)
                st.cache_data.clear()
                st.success(
                    f"Respaldo restaurado: {counts['config']} ajustes, {counts['overrides']} overrides, "
                    f"{counts['custom']} indicadores custom, {counts['destinatarios']} destinatarios."
                )
                st.rerun()
            except Exception as exc:
                st.error(f"Error al restaurar respaldo: {exc}")
