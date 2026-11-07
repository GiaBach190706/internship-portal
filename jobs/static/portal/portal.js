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
    function readJson(text, fallback) {
        try { return text ? JSON.parse(text) : fallback; } catch (error) { return fallback; }
    }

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
            var categoryGroups = readJson(select.getAttribute('data-category-groups'), {});
            var commonGroups = readJson(select.getAttribute('data-common-groups'), []);
            var categoryField = select.getAttribute('data-category-field');
            var savedCategories = readJson(select.getAttribute('data-category-selected'), []);

            // Lĩnh vực đang chọn: đọc ô lĩnh vực trong form (checkbox hoặc select), nếu không có thì dùng lĩnh vực đã lưu.
            function selectedCategories() {
                if (!categoryField || !select.form) { return savedCategories; }
                return Array.prototype.filter.call(
                    select.form.querySelectorAll('[name="' + categoryField + '"]'),
                    function (field) { return field.type === 'checkbox' ? field.checked : field.value; }
                ).map(function (field) { return field.value; });
            }

            function suggestionSections() {
                var fieldGroups = [];
                selectedCategories().forEach(function (id) {
                    (categoryGroups[id] || []).forEach(function (group) {
                        if (fieldGroups.indexOf(group) === -1) { fieldGroups.push(group); }
                    });
                });
                function pick(groups, limit) {
                    return options.filter(function (item) {
                        return !item.option.selected && groups.indexOf(item.group) !== -1;
                    }).slice(0, limit);
                }
                if (!fieldGroups.length) {
                    return [{ title: 'Gợi ý phổ biến', items: pick(commonGroups, 8) }];
                }
                return [
                    { title: 'Gợi ý theo lĩnh vực của bạn', items: pick(fieldGroups, 12) },
                    {
                        title: 'Kỹ năng chung',
                        items: pick(commonGroups.filter(function (group) { return fieldGroups.indexOf(group) === -1; }), 6)
                    }
                ];
            }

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
                var sections;
                if (keyword) {
                    var found = options.filter(function (item) {
                        return !item.option.selected && item.key.indexOf(keyword) !== -1;
                    }).slice(0, 8);
                    var typed = input.value.replace(/\s+/g, ' ').trim();
                    var exists = options.some(function (item) { return item.key === keyword; });
                    if (newInput && typed && typed.length <= 50 && !exists && !isTaken(keyword)) {
                        found.push({ create: typed });
                    }
                    sections = [{ title: '', items: found }];
                } else {
                    sections = suggestionSections();
                }
                items = [];
                sections.forEach(function (section) { items = items.concat(section.items); });

                menu.innerHTML = '';
                if (!items.length) {
                    menu.appendChild(el('div', 'portal-tags-empty', 'Không tìm thấy kỹ năng phù hợp.'));
                }
                activeIndex = Math.min(activeIndex, Math.max(items.length - 1, 0));
                var sectionStarts = {};
                var position = 0;
                sections.forEach(function (section) {
                    if (section.title && section.items.length) { sectionStarts[position] = section.title; }
                    position += section.items.length;
                });
                items.forEach(function (item, index) {
                    if (sectionStarts[index]) {
                        menu.appendChild(el('div', 'portal-tags-menu-title', sectionStarts[index]));
                    }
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
                    return {
                        label: label,
                        meta: extra.join(' · '),
                        key: key,
                        labelKey: normalize(label),
                        labelChars: normalizeChars(label)
                    };
                });
            }).catch(function () {
                return [];
            });
        }
        return suggestionCache[url];
    }

    // Chuẩn hóa từng ký tự (giữ nguyên độ dài) để tô đậm đúng vị trí phần chữ khớp.
    function normalizeChars(text) {
        return text.split('').map(function (char) {
            return char.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/đ/g, 'd').charAt(0) || char;
        }).join('');
    }

    function highlight(label, labelChars, tokens) {
        var span = el('span');
        var marked = new Array(label.length).fill(false);
        tokens.forEach(function (token) {
            var index = labelChars.indexOf(token);
            if (index !== -1) {
                for (var i = index; i < index + token.length; i += 1) { marked[i] = true; }
            }
        });
        var buffer = '';
        var bufferMarked = false;
        function flush() {
            if (!buffer) { return; }
            span.appendChild(bufferMarked ? el('mark', '', buffer) : document.createTextNode(buffer));
            buffer = '';
        }
        for (var i = 0; i < label.length; i += 1) {
            if (marked[i] !== bufferMarked) {
                flush();
                bufferMarked = marked[i];
            }
            buffer += label[i];
        }
        flush();
        return span;
    }

    // Ô chọn dạng combobox: bấm vào là xổ toàn bộ danh sách để cuộn chọn, gõ chữ thì lọc ngay
    // (không dấu, viết tắt) và tô đậm phần khớp. Vẫn cho phép tự nhập nếu không có trong danh sách.
    function setupSuggestInputs() {
        document.querySelectorAll('input[data-suggest]').forEach(function (input) {
            var url = input.getAttribute('data-suggest');
            var emptyText = input.getAttribute('data-suggest-empty') ||
                'Không có trong danh sách. Bạn cứ nhập đầy đủ tên rồi tiếp tục.';
            var wrap = el('div', 'portal-suggest');
            input.parentNode.insertBefore(wrap, input);
            wrap.appendChild(input);

            var toggle = el('button', 'portal-suggest-toggle');
            toggle.type = 'button';
            toggle.tabIndex = -1;
            toggle.setAttribute('aria-label', 'Mở danh sách');
            toggle.innerHTML = '<i class="bi bi-chevron-down"></i>';
            wrap.appendChild(toggle);

            var menu = el('div', 'portal-tags-menu portal-suggest-menu');
            menu.setAttribute('role', 'listbox');
            menu.hidden = true;
            wrap.appendChild(menu);
            input.setAttribute('role', 'combobox');
            input.setAttribute('aria-autocomplete', 'list');
            input.setAttribute('aria-expanded', 'false');

            var entries = [];
            var matches = [];
            var activeIndex = 0;
            var filtering = false;

            function currentTokens() {
                return filtering ? normalize(input.value).split(/\s+/).filter(Boolean) : [];
            }

            function search(tokens) {
                if (!tokens.length) { return entries; }
                var keyword = tokens.join(' ');
                return entries.filter(function (entry) {
                    return tokens.every(function (token) { return entry.key.indexOf(token) !== -1; });
                }).sort(function (a, b) {
                    var aStarts = a.labelKey.indexOf(keyword) === 0 ? 0 : 1;
                    var bStarts = b.labelKey.indexOf(keyword) === 0 ? 0 : 1;
                    return aStarts - bStarts || a.label.length - b.label.length;
                });
            }

            function setOpen(open) {
                menu.hidden = !open;
                wrap.classList.toggle('is-open', open);
                input.setAttribute('aria-expanded', open ? 'true' : 'false');
            }

            function scrollToActive() {
                var active = menu.querySelector('.is-active');
                if (active) { active.scrollIntoView({ block: 'nearest' }); }
            }

            function renderMenu() {
                var tokens = currentTokens();
                matches = search(tokens).slice(0, 300);
                menu.innerHTML = '';
                if (!matches.length) {
                    menu.appendChild(el('div', 'portal-tags-empty', emptyText));
                } else if (!tokens.length) {
                    menu.appendChild(el('div', 'portal-tags-menu-title', 'Gõ để lọc nhanh · ' + entries.length + ' lựa chọn'));
                }
                activeIndex = Math.min(activeIndex, Math.max(matches.length - 1, 0));
                matches.forEach(function (entry, index) {
                    var isSelected = entry.label === input.value;
                    var row = el('button', 'portal-tags-option' +
                        (index === activeIndex ? ' is-active' : '') +
                        (isSelected ? ' is-selected' : ''));
                    row.type = 'button';
                    row.setAttribute('role', 'option');
                    row.setAttribute('aria-selected', isSelected ? 'true' : 'false');
                    var text = el('span', 'portal-suggest-label');
                    var check = el('i', 'bi ' + (isSelected ? 'bi-check-circle-fill' : 'bi-circle'));
                    text.appendChild(check);
                    text.appendChild(highlight(entry.label, entry.labelChars, tokens));
                    row.appendChild(text);
                    if (entry.meta) { row.appendChild(el('small', '', entry.meta)); }
                    row.addEventListener('mousedown', function (event) {
                        event.preventDefault();
                        choose(entry);
                    });
                    menu.appendChild(row);
                });
                setOpen(true);
            }

            function open() {
                loadSuggestions(url).then(function (rows) {
                    entries = rows;
                    filtering = false;
                    var selected = entries.findIndex(function (entry) { return entry.label === input.value; });
                    activeIndex = selected === -1 ? 0 : selected;
                    renderMenu();
                    scrollToActive();
                });
            }

            function choose(entry) {
                if (!entry) { return; }
                input.value = entry.label;
                filtering = false;
                setOpen(false);
                input.dispatchEvent(new Event('change', { bubbles: true }));
            }

            input.addEventListener('focus', open);
            input.addEventListener('click', function () {
                if (menu.hidden) { open(); }
            });
            toggle.addEventListener('mousedown', function (event) {
                event.preventDefault();
                if (menu.hidden) {
                    input.focus();
                    open();
                } else {
                    setOpen(false);
                }
            });
            input.addEventListener('input', function () {
                filtering = true;
                activeIndex = 0;
                renderMenu();
                menu.scrollTop = 0;
            });
            input.addEventListener('blur', function () {
                setTimeout(function () { setOpen(false); }, 120);
            });
            input.addEventListener('keydown', function (event) {
                if (event.key === 'ArrowDown' && menu.hidden) {
                    event.preventDefault();
                    open();
                    return;
                }
                if (menu.hidden || !matches.length) { return; }
                if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
                    event.preventDefault();
                    var step = event.key === 'ArrowDown' ? 1 : -1;
                    activeIndex = (activeIndex + step + matches.length) % matches.length;
                    renderMenu();
                    scrollToActive();
                } else if (event.key === 'Enter') {
                    event.preventDefault();
                    choose(matches[activeIndex]);
                } else if (event.key === 'Escape' || event.key === 'Tab') {
                    setOpen(false);
                }
            });
        });
    }

    // Nút ♡ lưu tin: gửi bằng fetch để không tải lại trang; không có JS thì form vẫn gửi bình thường.
    function setupSaveButtons() {
        document.addEventListener('submit', function (event) {
            var form = event.target.closest ? event.target.closest('form[data-save-job]') : null;
            if (!form || !window.fetch) { return; }
            event.preventDefault();
            var button = form.querySelector('button');
            if (button.disabled) { return; }
            button.disabled = true;

            fetch(form.action, {
                method: 'POST',
                body: new FormData(form),
                headers: { 'X-Requested-With': 'XMLHttpRequest' },
                credentials: 'same-origin'
            }).then(function (response) {
                if (!response.ok) { throw new Error(response.status); }
                return response.json();
            }).then(function (data) {
                var jobId = form.getAttribute('data-save-job');
                document.querySelectorAll('form[data-save-job="' + jobId + '"]').forEach(function (other) {
                    var otherButton = other.querySelector('button');
                    otherButton.classList.toggle('is-saved', data.saved);
                    otherButton.setAttribute('aria-pressed', data.saved ? 'true' : 'false');
                    otherButton.title = data.saved ? 'Bỏ lưu tin' : 'Lưu tin';
                    var text = otherButton.querySelector('[data-save-text]');
                    if (text) { text.textContent = data.saved ? 'Đã lưu' : 'Lưu tin'; }
                    if (data.saved) {
                        otherButton.classList.remove('is-popping');
                        void otherButton.offsetWidth;
                        otherButton.classList.add('is-popping');
                    }
                });
                document.querySelectorAll('[data-saved-count]').forEach(function (counter) {
                    counter.textContent = data.count;
                });
                if (!data.saved && form.hasAttribute('data-remove-on-unsave')) {
                    var row = form.closest('[data-saved-item]');
                    if (row) { row.remove(); }
                    var list = document.querySelector('[data-saved-list]');
                    if (list && !list.querySelector('[data-saved-item]')) {
                        list.remove();
                        var empty = document.querySelector('[data-saved-empty]');
                        if (empty) { empty.hidden = false; }
                    }
                }
            }).catch(function () {
                form.submit();
            }).finally(function () {
                button.disabled = false;
            });
        });
    }

    // Form tìm kiếm (GET) không gửi các ô để trống, để URL kết quả gọn: /jobs/?category=marketing
    function setupCleanGetForms() {
        document.querySelectorAll('form#home-search').forEach(function (form) {
            form.addEventListener('submit', function () {
                Array.prototype.forEach.call(form.elements, function (field) {
                    if (field.name && !field.value) { field.disabled = true; }
                });
                setTimeout(function () {
                    Array.prototype.forEach.call(form.elements, function (field) { field.disabled = false; });
                }, 0);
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

    // Ô nhóm công việc chỉ hiện các nhóm thuộc ngành nghề đang chọn (optgroup trùng tên ngành).
    function setupGroupFilters() {
        document.querySelectorAll('select[data-filter-by]').forEach(function (select) {
            var source = document.getElementById(select.getAttribute('data-filter-by'));
            if (!source) { return; }

            function update() {
                var chosen = source.value ? source.options[source.selectedIndex].text.trim() : '';
                select.querySelectorAll('optgroup').forEach(function (group) {
                    var visible = !chosen || group.label === chosen;
                    group.hidden = !visible;
                    group.disabled = !visible;
                });
                var current = select.options[select.selectedIndex];
                if (current && current.parentNode.disabled) { select.value = ''; }
            }

            source.addEventListener('change', update);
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

    // Nút "Gửi lại email" bị khóa vài giây sau mỗi lần gửi: đếm ngược rồi mở lại.
    function setupResendCountdown() {
        document.querySelectorAll('[data-resend-wait]').forEach(function (button) {
            var left = parseInt(button.getAttribute('data-resend-wait'), 10) || 0;
            if (left <= 0) {
                return;
            }
            var label = button.innerHTML.replace(/\s*\(\d+s\)\s*$/, '');
            var timer = setInterval(function () {
                left -= 1;
                if (left <= 0) {
                    clearInterval(timer);
                    button.disabled = false;
                    button.removeAttribute('title');
                    button.innerHTML = label;
                } else {
                    button.innerHTML = label + ' (' + left + 's)';
                }
            }, 1000);
        });
    }

    document.addEventListener('DOMContentLoaded', function () {
        setupToasts();
        setupResendCountdown();
        setupPasswordToggles();
        setupSkillPickers();
        setupSuggestInputs();
        setupCheckLimits();
        setupGroupFilters();
        setupJobBadges();
        setupSaveButtons();
        setupCleanGetForms();
    });
})();
