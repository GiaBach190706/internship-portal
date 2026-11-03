// Tăng cường giao diện: chỉ thêm hành vi, trang vẫn dùng được khi tắt JavaScript.
(function () {
    'use strict';

    // Thông báo tự ẩn (trừ thông báo lỗi) và nút đóng.
    function setupToasts() {
        document.querySelectorAll('.portal-toast').forEach(function (toast) {
            function hide() {
                toast.classList.add('is-hiding');
                setTimeout(function () { toast.remove(); }, 260);
            }
            var closeButton = toast.querySelector('[data-toast-close]');
            if (closeButton) {
                closeButton.addEventListener('click', hide);
            }
            if (!toast.classList.contains('portal-toast-error')) {
                setTimeout(hide, 6000);
            }
        });
    }

    // Nút hiện/ẩn mật khẩu.
    function setupPasswordToggles() {
        document.querySelectorAll('.portal-field input[type="password"]').forEach(function (input) {
            var wrapper = document.createElement('div');
            wrapper.className = 'portal-password';
            input.parentNode.insertBefore(wrapper, input);
            wrapper.appendChild(input);

            var button = document.createElement('button');
            button.type = 'button';
            button.className = 'portal-password-toggle';
            button.setAttribute('aria-label', 'Hiện mật khẩu');
            button.innerHTML = '<i class="bi bi-eye"></i>';
            button.addEventListener('click', function () {
                var showing = input.type === 'text';
                input.type = showing ? 'password' : 'text';
                button.setAttribute('aria-label', showing ? 'Hiện mật khẩu' : 'Ẩn mật khẩu');
                button.innerHTML = showing ? '<i class="bi bi-eye"></i>' : '<i class="bi bi-eye-slash"></i>';
            });
            wrapper.appendChild(button);
        });
    }

    // Biến select multiple thành các chip bấm chọn (gom theo optgroup nếu có); select gốc vẫn giữ giá trị gửi lên.
    function setupChipSelects() {
        document.querySelectorAll('.portal-field[data-widget="selectmultiple"] select[multiple]').forEach(function (select) {
            var chips = document.createElement('div');
            chips.className = 'portal-chips';
            chips.setAttribute('role', 'group');

            function makeChip(option, container) {
                var chip = document.createElement('button');
                chip.type = 'button';
                chip.className = 'portal-chip' + (option.selected ? ' is-selected' : '');
                chip.textContent = option.text;
                chip.setAttribute('aria-pressed', option.selected ? 'true' : 'false');
                chip.addEventListener('click', function () {
                    option.selected = !option.selected;
                    chip.classList.toggle('is-selected', option.selected);
                    chip.setAttribute('aria-pressed', option.selected ? 'true' : 'false');
                    updateCount();
                });
                container.appendChild(chip);
            }

            Array.prototype.forEach.call(select.children, function (child) {
                if (child.tagName === 'OPTGROUP') {
                    var group = document.createElement('div');
                    group.className = 'portal-chip-group';
                    var label = document.createElement('div');
                    label.className = 'portal-chip-group-label';
                    label.textContent = child.label;
                    group.appendChild(label);
                    var items = document.createElement('div');
                    items.className = 'portal-chip-group-items';
                    Array.prototype.forEach.call(child.children, function (option) {
                        makeChip(option, items);
                    });
                    group.appendChild(items);
                    chips.appendChild(group);
                } else {
                    makeChip(child, chips);
                }
            });

            var counter = document.createElement('div');
            counter.className = 'portal-help';
            function updateCount() {
                var selected = Array.prototype.filter.call(select.options, function (option) {
                    return option.selected;
                }).length;
                counter.textContent = selected ? 'Đã chọn ' + selected + ' kỹ năng' : 'Bấm để chọn, bấm lần nữa để bỏ chọn.';
            }
            updateCount();

            if (select.options.length > 12) {
                var search = document.createElement('input');
                search.type = 'search';
                search.className = 'portal-input portal-chips-search';
                search.placeholder = 'Tìm nhanh kỹ năng...';
                search.addEventListener('input', function () {
                    var keyword = search.value.trim().toLowerCase();
                    chips.querySelectorAll('.portal-chip').forEach(function (chip) {
                        chip.hidden = keyword && chip.textContent.toLowerCase().indexOf(keyword) === -1;
                    });
                    chips.querySelectorAll('.portal-chip-group').forEach(function (group) {
                        group.hidden = !group.querySelector('.portal-chip:not([hidden])');
                    });
                });
                select.parentNode.insertBefore(search, select);
                chips.classList.add('is-scrollable');
            }
            select.parentNode.insertBefore(counter, select.nextSibling);

            select.hidden = true;
            select.parentNode.insertBefore(chips, select.nextSibling);
        });
    }

    // Huy hiệu "Mới" / "Sắp hết hạn" tính theo ngày trên trình duyệt.
    function setupJobBadges() {
        var today = new Date();
        today.setHours(0, 0, 0, 0);
        var dayMs = 24 * 60 * 60 * 1000;

        document.querySelectorAll('[data-job-badges]').forEach(function (holder) {
            var badges = [];
            var created = holder.getAttribute('data-created');
            var deadline = holder.getAttribute('data-deadline');

            if (created) {
                var createdDate = new Date(created + 'T00:00:00');
                if ((today - createdDate) / dayMs <= 3) {
                    badges.push('<span class="portal-badge portal-badge-new"><i class="bi bi-stars"></i>Mới</span>');
                }
            }
            if (deadline) {
                var deadlineDate = new Date(deadline + 'T00:00:00');
                var daysLeft = Math.round((deadlineDate - today) / dayMs);
                if (daysLeft >= 0 && daysLeft <= 7) {
                    var text = daysLeft === 0 ? 'Hết hạn hôm nay' : 'Còn ' + daysLeft + ' ngày';
                    badges.push('<span class="portal-badge portal-badge-urgent"><i class="bi bi-alarm"></i>' + text + '</span>');
                }
            }
            if (badges.length) {
                holder.innerHTML = badges.join(' ');
                holder.hidden = false;
            }
        });
    }

    document.addEventListener('DOMContentLoaded', function () {
        setupToasts();
        setupPasswordToggles();
        setupChipSelects();
        setupJobBadges();
    });
})();
