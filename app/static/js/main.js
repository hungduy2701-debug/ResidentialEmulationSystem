document.addEventListener("DOMContentLoaded", function () {
  // Ẩn/hiện mật khẩu ở trang đăng nhập
  const toggleBtn = document.getElementById("togglePassword");
  const passwordInput = document.getElementById("password");
  if (toggleBtn && passwordInput) {
    toggleBtn.addEventListener("click", function () {
      const isPassword = passwordInput.getAttribute("type") === "password";
      passwordInput.setAttribute("type", isPassword ? "text" : "password");
      const icon = toggleBtn.querySelector("i");
      if (icon) {
        icon.className = isPassword ? "bi bi-eye-slash" : "bi bi-eye";
      }
    });
  }

  // Toggle sidebar trên màn hình nhỏ
  const sidebarToggle = document.getElementById("sidebarToggle");
  const sidebar = document.getElementById("appSidebar");
  const backdrop = document.getElementById("sidebarBackdrop");
  if (sidebarToggle && sidebar && backdrop) {
    const closeSidebar = () => {
      sidebar.classList.remove("show");
      backdrop.classList.remove("show");
    };
    sidebarToggle.addEventListener("click", () => {
      sidebar.classList.toggle("show");
      backdrop.classList.toggle("show");
    });
    backdrop.addEventListener("click", closeSidebar);
  }

  // Modal xác nhận dùng chung cho các hành động POST (xóa, khóa, gửi...)
  const confirmModalEl = document.getElementById("confirmActionModal");
  if (confirmModalEl) {
    const confirmForm = document.getElementById("confirmActionForm");
    const confirmTitle = document.getElementById("confirmActionTitle");
    const confirmBody = document.getElementById("confirmActionBody");
    const confirmBtn = document.getElementById("confirmActionSubmit");

    confirmModalEl.addEventListener("show.bs.modal", function (event) {
      const trigger = event.relatedTarget;
      if (!trigger) return;
      const actionUrl = trigger.getAttribute("data-action-url");
      const title = trigger.getAttribute("data-confirm-title") || "Xác nhận thao tác";
      const message =
        trigger.getAttribute("data-confirm-message") ||
        "Bạn có chắc chắn muốn thực hiện thao tác này?";
      const btnText = trigger.getAttribute("data-confirm-btn") || "Xác nhận";
      const btnClass = trigger.getAttribute("data-confirm-btn-class") || "btn-danger";

      if (actionUrl) confirmForm.setAttribute("action", actionUrl);
      confirmTitle.textContent = title;
      confirmBody.textContent = message;
      confirmBtn.textContent = btnText;
      confirmBtn.className = "btn " + btnClass;
    });
  }
});
