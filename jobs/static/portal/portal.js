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

    // Bỏ dấu tiếng Việt để gõ "ke toan" vẫn tìm ra "Kế toán".
    function normalize(text) {
        return text.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/đ/g, 'd').trim();
    }

    function el(tag, className, text) {
        var node = document.createElement(tag);
        if (className) { node.className = className; }
        if (text !== undefined) { node.textContent = text; }
        return node;
    }

    // Ô chọn kỹ năng dạng "gõ để tìm": chỉ hiện kỹ năng đã chọn, gợi ý khi gõ và cho thêm
    // kỹ năng mới (ghi vào ô new_skills). Select gốc vẫn giữ giá trị gửi lên máy chủ.
    function setupSkillPickers() {
        document.querySelectorAll('.portal-field[data-widget="selectmultiple"] select[multiple]').forEach(function (select) {
            var newInput = select.form ? select.form.querySelector('input[name="new_skills"]') : null;
            var newField = newInput ? newInput.closest('.portal-field') : null;
            var options = Array.prototype.map.call(select.options, function (option) {
                var parent = option.parentNode;
                return {
                    option: option,
                    name: option.text,
                    key: normalize(option.text),
                    group: parent.tagName === 'OPTGROUP' ? parent.label : ''
                };
            });
            var newNames = [];
            if (newInput) {
                newInput.value.split(/[,;\n]/).forEach(function (raw) {
                    var name = raw.replace(/\s+/g, ' ').trim();
                    if (name) { newNames.push(name); }
                });
            }

            var wrap = el('div', 'portal-tags-wrap');
            var box = el('div', 'portal-tags');
            var input = el('input', 'portal-tags-input');
            input.type = 'text';
            input.setAttribute('autocomplete', 'off');
            input.setAttribute('aria-label', 'Tìm hoặc thêm kỹ năng');
            input.placeholder = 'Gõ để tìm kỹ năng, VD: Excel, giao tiếp...';
            var menu = el('div', 'portal-tags-menu');
            menu.setAttribute('role', 'listbox');
            menu.hidden = true;
            var hint = el('div', 'portal-help');
            box.appendChild(input);
            wrap.appendChild(box);
            wrap.appendChild(menu);

            var items = [];
            var activeIndex = 0;

            function isTaken(key) {
                return options.some(function (item) { return item.option.selected && item.key === key; }) ||
                    newNames.some(function (name) { return normalize(name) === key; });
            }

            function syncNew() {
                if (newInput) { newInput.value = newNames.join(', '); }
            }

            function makeTag(label, isNew, onRemove) {
                var tag = el('span', 'portal-tag-item' + (isNew ? ' is-new' : ''));
                tag.appendChild(el('span', '', label));
                var remove = el('button', 'portal-tag-remove');
                remove.type = 'button';
                remove.setAttribute('aria-label', 'Bỏ ' + label);
                remove.innerHTML = '<i class="bi bi-x"></i>';
                remove.addEventListener('click', function () {
                    onRemove();
                    render();
                    input.focus();
                });
                tag.appendChild(remove);
                box.insertBefore(tag, input);
            }

            function render() {
                box.querySelectorAll('.portal-tag-item').forEach(function (tag) { tag.remove(); });
                var count = 0;
                options.forEach(function (item) {
                    if (item.option.selected) {
                        count += 1;
                        makeTag(item.name, false, function () { item.option.selected = false; });
                    }
                });
                newNames.forEach(function (name, index) {
                    count += 1;
                    makeTag(name, true, function () {
                        newNames.splice(index, 1);
                        syncNew();
                    });
                });
                hint.textContent = count
                    ? 'Đã chọn ' + count + ' kỹ năng.'
                    : 'Chưa chọn kỹ năng nào. Gõ để tìm hoặc chọn nhanh từ gợi ý.';
                if (!menu.hidden) { renderMenu(); }
            }

            function renderMenu() {
                var keyword = normalize(input.value);
                items = [];
                options.forEach(function (item) {
                    if (item.option.selected || items.length >= 8) { return; }
                    if (!keyword || item.key.indexOf(keyword) !== -1) { items.push(item); }
                });
                var typed = input.value.replace(/\s+/g, ' ').trim();
                var exists = options.some(function (item) { return item.key === keyword; });
                if (newInput && typed && typed.length <= 50 && !exists && !isTaken(keyword)) {
                    items.push({ create: typed });
                }

                menu.innerHTML = '';
                if (!keyword) {
                    menu.appendChild(el('div', 'portal-tags-menu-title', 'Gợi ý phổ biến'));
                }
                if (!items.length) {
                    menu.appendChild(el('div', 'portal-tags-empty', 'Không tìm thấy kỹ năng phù hợp.'));
                }
                activeIndex = Math.min(activeIndex, Math.max(items.length - 1, 0));
                items.forEach(function (item, index) {
                    var row = el('button', 'portal-tags-option' + (index === activeIndex ? ' is-active' : ''));
                    row.type = 'button';
                    row.setAttribute('role', 'option');
                    if (item.create) {
                        row.appendChild(el('span', '', '+ Thêm "' + item.create + '"'));
                        row.appendChild(el('small', '', 'Kỹ năng mới'));
                    } else {
                        row.appendChild(el('span', '', item.name));
                        row.appendChild(el('small', '', item.group));
                    }
                    row.addEventListener('mousedown', function (event) {
                        event.preventDefault();
                        choose(item);
                    });
                    menu.appendChild(row);
                });
            }

            function choose(item) {
                if (!item) { return; }
                if (item.create) {
                    newNames.push(item.create);
                    syncNew();
                } else {
                    item.option.selected = true;
                }
                input.value = '';
                activeIndex = 0;
                render();
                renderMenu();
            }

            input.addEventListener('focus', function () {
                menu.hidden = false;
                renderMenu();
            });
            input.addEventListener('blur', function () {
                setTimeout(function () { menu.hidden = true; }, 120);
            });
            input.addEventListener('input', function () {
                activeIndex = 0;
                menu.hidden = false;
                renderMenu();
            });
            input.addEventListener('keydown', function (event) {
                if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
                    event.preventDefault();
                    var step = event.key === 'ArrowDown' ? 1 : -1;
                    activeIndex = (activeIndex + step + items.length) % Math.max(items.length, 1);
                    renderMenu();
                } else if (event.key === 'Enter' || event.key === ',') {
                    event.preventDefault();
                    if (input.value.trim()) { choose(items[activeIndex]); }
                } else if (event.key === 'Escape') {
                    menu.hidden = true;
                } else if (event.key === 'Backspace' && !input.value) {
                    if (newNames.length) {
                        newNames.pop();
                        syncNew();
                    } else {
                        var selected = options.filter(function (item) { return item.option.selected; });
                        if (selected.length) { selected[selected.length - 1].option.selected = false; }
                    }
                    render();
                }
            });
            box.addEventListener('click', function (event) {
                if (event.target === box) { input.focus(); }
            });

            select.hidden = true;
            select.parentNode.insertBefore(wrap, select.nextSibling);
            wrap.parentNode.insertBefore(hint, wrap.nextSibling);
            if (newField && !newField.querySelector('.portal-error')) {
                newField.hidden = true;
            }
            render();
        });
    }

    // Ô nhập có gợi ý từ file JSON (trường đại học, ngành học). Chỉ tải dữ liệu khi người dùng
    // bấm vào ô; vẫn cho phép tự nhập giá trị không có trong danh sách.
    var suggestionCache = {};

    function loadSuggestions(url) {
        if (!suggestionCache[url]) {
            suggestionCache[url] = fetch(url).then(function (response) {
                return response.ok ? response.json() : [];
            }).then(function (rows) {
                return rows.map(function (row) {
                    var label = row[0];
                    var extra = row.slice(1).filter(Boolean);
                    var key = normalize(label + ' ' + extra.join(' '));
                    // Cho phép gõ tắt "dh" / "dhqg" / "hv" thay cho "đại học" / "học viện".
                    key += ' ' + key.replace(/dai hoc quoc gia/g, 'dhqg').replace(/dai hoc/g, 'dh').replace(/hoc vien/g, 'hv');
                    return { label: label, meta: extra.join(' · '), key: key, labelKey: normalize(label) };
                });
            }).catch(function () {
                return [];
            });
        }
        return suggestionCache[url];
    }

    function setupSuggestInputs() {
        document.querySelectorAll('input[data-suggest]').forEach(function (input) {
            var url = input.getAttribute('data-suggest');
            var wrap = el('div', 'portal-suggest');
            input.parentNode.insertBefore(wrap, input);
            wrap.appendChild(input);
            var menu = el('div', 'portal-tags-menu');
            menu.setAttribute('role', 'listbox');
            menu.hidden = true;
            wrap.appendChild(menu);
            input.setAttribute('role', 'combobox');
            input.setAttribute('aria-autocomplete', 'list');

            var entries = [];
            var matches = [];
            var activeIndex = 0;

            function search() {
                var keyword = normalize(input.value);
                if (!keyword) { return []; }
                var tokens = keyword.split(/\s+/);
                var found = entries.filter(function (entry) {
                    return tokens.every(function (token) { return entry.key.indexOf(token) !== -1; });
                });
                found.sort(function (a, b) {
                    var aStarts = a.labelKey.indexOf(keyword) === 0 ? 0 : 1;
                    var bStarts = b.labelKey.indexOf(keyword) === 0 ? 0 : 1;
                    return aStarts - bStarts || a.label.length - b.label.length;
                });
                return found.slice(0, 8);
            }

            function renderMenu() {
                matches = search();
                menu.innerHTML = '';
                if (!input.value.trim()) {
                    menu.hidden = true;
                    return;
                }
                if (!matches.length) {
                    menu.appendChild(el('div', 'portal-tags-empty', 'Không có trong danh sách gợi ý. Bạn cứ nhập đầy đủ tên.'));
                }
                activeIndex = Math.min(activeIndex, Math.max(matches.length - 1, 0));
                matches.forEach(function (entry, index) {
                    var row = el('button', 'portal-tags-option' + (index === activeIndex ? ' is-active' : ''));
                    row.type = 'button';
                    row.setAttribute('role', 'option');
                    row.appendChild(el('span', '', entry.label));
                    if (entry.meta) { row.appendChild(el('small', '', entry.meta)); }
                    row.addEventListener('mousedown', function (event) {
                        event.preventDefault();
                        choose(entry);
                    });
                    menu.appendChild(row);
                });
                menu.hidden = false;
            }

            function choose(entry) {
                if (!entry) { return; }
                input.value = entry.label;
                menu.hidden = true;
            }

            input.addEventListener('focus', function () {
                loadSuggestions(url).then(function (rows) {
                    entries = rows;
                    if (document.activeElement === input) { renderMenu(); }
                });
            });
            input.addEventListener('input', function () {
                activeIndex = 0;
                renderMenu();
            });
            input.addEventListener('blur', function () {
                setTimeout(function () { menu.hidden = true; }, 120);
            });
            input.addEventListener('keydown', function (event) {
                if (menu.hidden || !matches.length) { return; }
                if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
                    event.preventDefault();
                    var step = event.key === 'ArrowDown' ? 1 : -1;
                    activeIndex = (activeIndex + step + matches.length) % matches.length;
                    renderMenu();
                } else if (event.key === 'Enter') {
                    event.preventDefault();
                    choose(matches[activeIndex]);
                } else if (event.key === 'Escape') {
                    menu.hidden = true;
                }
            });
        });
    }

    // Giới hạn số lựa chọn (VD: tối đa 3 lĩnh vực) và hiển thị số đã chọn.
    function setupCheckLimits() {
        document.querySelectorAll('[data-max-checked]').forEach(function (group) {
            var max = parseInt(group.getAttribute('data-max-checked'), 10);
            var boxes = group.querySelectorAll('input[type="checkbox"]');
            var field = group.closest('.portal-field');
            var counter = field ? field.querySelector('[data-category-count]') : null;

            function update() {
                var checked = Array.prototype.filter.call(boxes, function (box) { return box.checked; }).length;
                boxes.forEach(function (box) {
                    box.disabled = !box.checked && checked >= max;
                    box.closest('label').classList.toggle('is-disabled', box.disabled);
                });
                if (counter) { counter.textContent = '(' + checked + '/' + max + ')'; }
            }

            boxes.forEach(function (box) { box.addEventListener('change', update); });
            update();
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
        setupSkillPickers();
        setupSuggestInputs();
        setupCheckLimits();
        setupJobBadges();
    });
})();
