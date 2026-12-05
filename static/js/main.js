/* ========================================
   BookHub — Animations + Password Toggle
   حطه قبل </body> :  <script src="{% static 'js/bookhub.js' %}"></script>
======================================== */

document.addEventListener("DOMContentLoaded", function () {
    var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    /* ---------- 1) Navbar تتغير مع الـ scroll ---------- */
    var navbar = document.querySelector(".bookhub-navbar");
    if (navbar) {
        var onScroll = function () {
            navbar.classList.toggle("is-scrolled", window.scrollY > 20);
        };
        onScroll();
        window.addEventListener("scroll", onScroll, { passive: true });
    }

    /* ---------- 2) Scroll reveal للكتب والكروت ---------- */
    var targets = document.querySelectorAll(
        ".book-card, .bookhub-card, .footer-quote, .section-title, .section-description"
    );

    if (!reduceMotion && "IntersectionObserver" in window) {
        var observer = new IntersectionObserver(
            function (entries) {
                entries.forEach(function (entry) {
                    if (entry.isIntersecting) {
                        entry.target.classList.add("is-visible");
                        observer.unobserve(entry.target);
                    }
                });
            },
            { threshold: 0.12, rootMargin: "0px 0px -40px 0px" }
        );

        targets.forEach(function (el) {
            // تأخير بسيط بين الكروت (stagger) - بحد أقصى 500ms
            var index = Array.prototype.indexOf.call(
                el.parentElement ? el.parentElement.children : [],
                el
            );
            el.style.setProperty("--reveal-delay", Math.min(index * 70, 500) + "ms");
            el.classList.add("reveal");
            observer.observe(el);
        });
    }

    /* ---------- 3) Ripple effect على الأزرار ---------- */
    if (!reduceMotion) {
        document.querySelectorAll(".btn-bookhub, .signup-btn").forEach(function (btn) {
            btn.addEventListener("click", function (e) {
                var rect = btn.getBoundingClientRect();
                var size = Math.max(rect.width, rect.height);
                var ripple = document.createElement("span");
                ripple.className = "bh-ripple";
                ripple.style.width = ripple.style.height = size + "px";
                ripple.style.left = e.clientX - rect.left - size / 2 + "px";
                ripple.style.top = e.clientY - rect.top - size / 2 + "px";
                btn.appendChild(ripple);
                setTimeout(function () {
                    ripple.remove();
                }, 600);
            });
        });
    }

    /* ---------- 4) إظهار / إخفاء الباسورد ---------- */
    var EYE =
        '<svg class="icon-eye" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' +
        '<path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>';
    var EYE_OFF =
        '<svg class="icon-eye-off" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' +
        '<path d="M17.94 17.94A10.94 10.94 0 0 1 12 20C5 20 1 12 1 12a18.5 18.5 0 0 1 5.06-5.94"/>' +
        '<path d="M9.9 4.24A9.1 9.1 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19"/>' +
        '<path d="M14.12 14.12a3 3 0 1 1-4.24-4.24"/><line x1="1" y1="1" x2="23" y2="23"/></svg>';

    document.querySelectorAll('input[type="password"]').forEach(function (input) {
        if (input.dataset.toggleReady) return;
        input.dataset.toggleReady = "true";

        // لف الـ input جوه wrapper
        var wrapper = document.createElement("div");
        wrapper.className = "password-wrapper";
        input.parentNode.insertBefore(wrapper, input);
        wrapper.appendChild(input);

        var btn = document.createElement("button");
        btn.type = "button";
        btn.className = "password-toggle";
        btn.setAttribute("aria-label", "إظهار الباسورد");
        btn.setAttribute("aria-pressed", "false");
        btn.innerHTML = EYE + EYE_OFF;
        wrapper.appendChild(btn);

        btn.addEventListener("click", function () {
            var show = input.type === "password";
            input.type = show ? "text" : "password";
            btn.classList.toggle("is-visible", show);
            btn.setAttribute("aria-pressed", String(show));
            btn.setAttribute("aria-label", show ? "إخفاء الباسورد" : "إظهار الباسورد");
            input.focus();
        });
    });
});