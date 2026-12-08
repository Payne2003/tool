"""Trang Quản lý Workflow & Skill: xem/sửa SKILL.md, nhập skill từ thư mục/.zip, đồng bộ sang Claude Code & Codex."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from core.workflows import WorkflowError
from ..widgets import Pill, make_button


class WorkflowsPage(QWidget):
    key = "workflows"
    title = "Workflow & Skill"

    def __init__(self, main_window):
        super().__init__()
        self.win = main_window
        self._current_slug = ""
        self._current_skill = ""
        self.setObjectName("pageRoot")

        root = QVBoxLayout(self)
        root.setContentsMargins(32, 22, 32, 24)
        root.setSpacing(16)

        head = QHBoxLayout()
        lh = QVBoxLayout()
        lh.setSpacing(2)
        t = QLabel("Workflow & Thư viện Skill CLI")
        t.setObjectName("pageTitle")
        sub = QLabel("Quản lý bộ kỹ năng (SKILL.md) dùng chung cho Claude Code và Codex CLI.")
        sub.setObjectName("muted")
        lh.addWidget(t)
        lh.addWidget(sub)
        head.addLayout(lh, 1)
        head.addWidget(make_button("Đồng bộ tất cả", self._sync_all))
        head.addWidget(make_button("+ Tạo Workflow mới", self._create_workflow, "primary"))
        root.addLayout(head)

        body = QHBoxLayout()
        body.setSpacing(18)

        # ---- Cột trái: Danh sách Workflow ----
        left_card = QFrame()
        left_card.setObjectName("card")
        left_card.setFixedWidth(285)
        ll = QVBoxLayout(left_card)
        ll.setContentsMargins(14, 14, 14, 14)
        ll.setSpacing(10)
        lt = QLabel("Danh sách Workflow")
        lt.setObjectName("cardTitle")
        ll.addWidget(lt)
        self.wf_list = QListWidget()
        self.wf_list.currentItemChanged.connect(self._on_wf_changed)
        ll.addWidget(self.wf_list, 1)
        body.addWidget(left_card)

        # ---- Cột phải: Chi tiết & Trình sửa SKILL.md ----
        right = QVBoxLayout()
        right.setSpacing(14)

        # Thông tin Workflow
        info_card = QFrame()
        info_card.setObjectName("card")
        il = QVBoxLayout(info_card)
        il.setContentsMargins(18, 16, 18, 16)
        il.setSpacing(10)

        ihead = QHBoxLayout()
        self.wf_name = QLabel("Chọn một workflow")
        self.wf_name.setObjectName("sectionTitle")
        self.wf_slug_pill = Pill("", "accent")
        ihead.addWidget(self.wf_name)
        ihead.addWidget(self.wf_slug_pill)
        ihead.addStretch(1)
        self.sync_btn = make_button("Đồng bộ sang Claude & Codex", self._sync_current, "primary")
        self.import_btn = make_button("+ Nhập Skill (.zip / thư mục)", self._import_skill)
        self.del_wf_btn = make_button("Xóa", self._delete_workflow, "danger")
        ihead.addWidget(self.import_btn)
        ihead.addWidget(self.sync_btn)
        ihead.addWidget(self.del_wf_btn)
        il.addLayout(ihead)

        self.wf_desc = QLabel("")
        self.wf_desc.setObjectName("muted")
        self.wf_desc.setWordWrap(True)
        il.addWidget(self.wf_desc)

        cmd_row = QHBoxLayout()
        cmd_row.addWidget(QLabel("Lệnh gọi workflow:"))
        self.wf_cmd = QLineEdit()
        save_cmd = make_button("Lưu lệnh", self._save_workflow_cmd)
        cmd_row.addWidget(self.wf_cmd, 1)
        cmd_row.addWidget(save_cmd)
        il.addLayout(cmd_row)
        right.addWidget(info_card)

        # Khu vực Skill + Editor SKILL.md
        skill_card = QFrame()
        skill_card.setObjectName("card")
        sl = QHBoxLayout(skill_card)
        sl.setContentsMargins(16, 14, 16, 14)
        sl.setSpacing(14)

        sk_left = QVBoxLayout()
        sk_left.setSpacing(8)
        sk_head = QHBoxLayout()
        sk_t = QLabel("Kỹ năng (SKILL.md)")
        sk_t.setObjectName("cardTitle")
        sk_head.addWidget(sk_t)
        sk_head.addStretch(1)
        sk_head.addWidget(make_button("+ Thêm", self._new_skill, "ghost"))
        sk_left.addLayout(sk_head)

        self.skill_list = QListWidget()
        self.skill_list.setFixedWidth(220)
        self.skill_list.currentItemChanged.connect(self._on_skill_changed)
        sk_left.addWidget(self.skill_list, 1)
        sl.addLayout(sk_left)

        sk_right = QVBoxLayout()
        sk_right.setSpacing(8)
        ed_head = QHBoxLayout()
        self.skill_title = QLabel("Chọn kỹ năng để xem / chỉnh sửa")
        self.skill_title.setObjectName("fieldLabel")
        ed_head.addWidget(self.skill_title, 1)
        ed_head.addWidget(make_button("Lưu SKILL.md", self._save_skill, "primary"))
        sk_right.addLayout(ed_head)

        self.skill_editor = QPlainTextEdit()
        self.skill_editor.setPlaceholderText("Nội dung SKILL.md của kỹ năng đang chọn...")
        sk_right.addWidget(self.skill_editor, 1)
        sl.addLayout(sk_right, 1)
        right.addWidget(skill_card, 3)

        # Yêu cầu AI cập nhật skill (requests.md)
        req_card = QFrame()
        req_card.setObjectName("card")
        rl = QHBoxLayout(req_card)
        rl.setContentsMargins(16, 12, 16, 12)
        rl.setSpacing(10)
        self.req_input = QLineEdit()
        self.req_input.setPlaceholderText("Ghi yêu cầu cải thiện skill (vd: thêm 2 mẫu hook bán hàng mạnh hơn)...")
        rl.addWidget(self.req_input, 1)
        rl.addWidget(make_button("Gửi yêu cầu", self._add_request))
        rl.addWidget(make_button("Chạy CLI sửa Skill", self._apply_requests, "primary"))
        right.addWidget(req_card)

        body.addLayout(right, 1)
        root.addLayout(body, 1)

        self.reload()

    def reload(self):
        selected = self._current_slug
        self.wf_list.blockSignals(True)
        self.wf_list.clear()
        items = self.win.workflows.list()
        target_row = 0
        for idx, w in enumerate(items):
            badge = "Mặc định" if w["builtin"] else "Tự tạo"
            it = QListWidgetItem(f"{w['name']}\n{w['slug']} · {badge}")
            it.setData(Qt.UserRole, w["slug"])
            self.wf_list.addItem(it)
            if w["slug"] == selected:
                target_row = idx
        self.wf_list.blockSignals(False)
        if items:
            self.wf_list.setCurrentRow(target_row)
            self._load_workflow(items[target_row]["slug"])

    def _on_wf_changed(self, current: QListWidgetItem | None):
        if current:
            self._load_workflow(current.data(Qt.UserRole))

    def _load_workflow(self, slug: str):
        self._current_slug = slug
        try:
            data = self.win.workflows.load(slug)
        except WorkflowError:
            return
        self.wf_name.setText(data["name"])
        self.wf_slug_pill.set(data["slug"], "accent")
        self.wf_desc.setText(data.get("description") or "Chưa có mô tả.")
        self.wf_cmd.setText(data.get("command") or "")
        self.del_wf_btn.setVisible(not data.get("builtin"))

        self.skill_list.blockSignals(True)
        self.skill_list.clear()
        for sk in data.get("skills") or []:
            it = QListWidgetItem(sk["name"])
            it.setData(Qt.UserRole, sk["name"])
            self.skill_list.addItem(it)
        self.skill_list.blockSignals(False)
        if self.skill_list.count():
            self.skill_list.setCurrentRow(0)
            self._load_skill(self.skill_list.item(0).data(Qt.UserRole))
        else:
            self._current_skill = ""
            self.skill_title.setText("Chưa có kỹ năng nào trong workflow này")
            self.skill_editor.clear()

    def _on_skill_changed(self, current: QListWidgetItem | None):
        if current:
            self._load_skill(current.data(Qt.UserRole))

    def _load_skill(self, skill_name: str):
        self._current_skill = skill_name
        self.skill_title.setText(f"workflows/{self._current_slug}/skills/{skill_name}/SKILL.md")
        try:
            self.skill_editor.setPlainText(self.win.workflows.read_skill(self._current_slug, skill_name))
        except WorkflowError as err:
            self.skill_editor.setPlainText(str(err))

    def _save_skill(self):
        if not self._current_slug or not self._current_skill:
            return
        self.win.workflows.write_skill(self._current_slug, self._current_skill, self.skill_editor.toPlainText())
        self.win.toast(f"Đã lưu SKILL.md của «{self._current_skill}».")

    def _new_skill(self):
        if not self._current_slug:
            return
        name, ok = QInputDialog.getText(self, "Tạo kỹ năng mới", "Tên thư mục kỹ năng (không dấu, vd: hook-ban-hang):")
        if not ok or not name.strip():
            return
        template = f"---\nname: {name.strip()}\ndescription: Mô tả ngắn về kỹ năng này.\n---\n\n# {name.strip()}\n\n1. Hướng dẫn bước 1.\n"
        self.win.workflows.write_skill(self._current_slug, name.strip(), template)
        self._load_workflow(self._current_slug)
        self.win.toast(f"Đã tạo kỹ năng «{name.strip()}».")

    def _save_workflow_cmd(self):
        if not self._current_slug:
            return
        data = self.win.workflows.load(self._current_slug)
        data["command"] = self.wf_cmd.text().strip()
        self.win.workflows.save(data)
        self.win.toast("Đã lưu câu lệnh workflow.")

    def _create_workflow(self):
        name, ok = QInputDialog.getText(self, "Tạo Workflow mới", "Tên workflow (vd: Review Mỹ Phẩm):")
        if not ok or not name.strip():
            return
        desc, _ = QInputDialog.getText(self, "Mô tả ngắn", "Mô tả công dụng của workflow này:")
        saved = self.win.workflows.save({"name": name.strip(), "description": desc.strip()})
        self._current_slug = saved["slug"]
        self.reload()
        self.win.on_workflows_changed()
        self.win.toast(f"Đã tạo workflow «{saved['name']}».")

    def _delete_workflow(self):
        if not self._current_slug:
            return
        reply = QMessageBox.question(
            self, "Xóa workflow", f"Chuyển workflow «{self._current_slug}» vào workflows-deleted/?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if reply != QMessageBox.Yes:
            return
        try:
            self.win.workflows.delete(self._current_slug)
            self._current_slug = ""
            self.reload()
            self.win.on_workflows_changed()
            self.win.toast("Đã xóa workflow.")
        except WorkflowError as err:
            self.win.toast(str(err), error=True)

    def _import_skill(self):
        if not self._current_slug:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Chọn file .zip chứa kỹ năng", "", "Skill Zip (*.zip)")
        if not path:
            path = QFileDialog.getExistingDirectory(self, "Hoặc chọn thư mục chứa SKILL.md")
        if not path:
            return
        try:
            names = self.win.workflows.import_skills(self._current_slug, path, overwrite=True)
            self._load_workflow(self._current_slug)
            self.win.toast(f"Đã nhập kỹ năng: {', '.join(names)}")
        except WorkflowError as err:
            self.win.toast(str(err), error=True)

    def _sync_current(self):
        if not self._current_slug:
            return
        res = self.win.workflows.sync(self._current_slug)
        self.win.toast(f"Đồng bộ xong: {res['copied']} mới · {res['unchanged']} giữ nguyên · {res['conflict']} xung đột.")

    def _sync_all(self):
        total_copied, total_conflict = 0, 0
        for w in self.win.workflows.list():
            res = self.win.workflows.sync(w["slug"])
            total_copied += res["copied"]
            total_conflict += res["conflict"]
        self.win.toast(f"Đã đồng bộ toàn bộ workflow ({total_copied} bản mới, {total_conflict} xung đột).")

    def _add_request(self):
        if not self._current_slug:
            return
        text = self.req_input.text().strip()
        if not text:
            return
        try:
            self.win.workflows.add_request(self._current_slug, text, self._current_skill)
            self.req_input.clear()
            self.win.toast("Đã ghi yêu cầu vào requests.md.")
        except WorkflowError as err:
            self.win.toast(str(err), error=True)

    def _apply_requests(self):
        if not self._current_slug:
            return
        text = self.req_input.text().strip()
        if text:
            self.win.workflows.add_request(self._current_slug, text, self._current_skill)
            self.req_input.clear()
        try:
            self.win.workflows.run(self._current_slug, engine=self.win.settings.get("engine", "auto"), mode="apply")
            self.win.show_page("runner")
            self.win.toast("Đang chạy CLI để tự cập nhật SKILL.md theo yêu cầu…")
        except WorkflowError as err:
            self.win.toast(str(err), error=True)
