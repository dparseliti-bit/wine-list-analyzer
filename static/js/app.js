document.addEventListener('DOMContentLoaded', function() {
    // Tab navigation
    const tabBtns = document.querySelectorAll('.tab-btn');
    const tabContents = document.querySelectorAll('.tab-content');

    tabBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            const tabId = btn.dataset.tab;

            tabBtns.forEach(b => b.classList.remove('active'));
            tabContents.forEach(c => c.classList.remove('active'));

            btn.classList.add('active');
            document.getElementById(tabId).classList.add('active');

            // Load restaurants when switching to featured or full-list tabs
            if (tabId === 'featured' || tabId === 'full-list') {
                loadRestaurants();
            }
        });
    });

    // Wine sub-tabs
    const wineTabBtns = document.querySelectorAll('.wine-tab-btn');
    const wineTabContents = document.querySelectorAll('.wine-tab-content');

    wineTabBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            const tabId = btn.dataset.wineTab;

            wineTabBtns.forEach(b => b.classList.remove('active'));
            wineTabContents.forEach(c => c.classList.remove('active'));

            btn.classList.add('active');
            document.getElementById(tabId).classList.add('active');
        });
    });

    // Image upload
    const imageDropZone = document.getElementById('image-drop-zone');
    const imageInput = document.getElementById('image-input');
    const imagePreview = document.getElementById('image-preview');
    let selectedImageData = null;

    imageDropZone.addEventListener('click', () => imageInput.click());

    imageDropZone.addEventListener('dragover', (e) => {
        e.preventDefault();
        imageDropZone.classList.add('dragover');
    });

    imageDropZone.addEventListener('dragleave', () => {
        imageDropZone.classList.remove('dragover');
    });

    imageDropZone.addEventListener('drop', (e) => {
        e.preventDefault();
        imageDropZone.classList.remove('dragover');
        const file = e.dataTransfer.files[0];
        if (file && file.type.startsWith('image/')) {
            handleImageFile(file);
        }
    });

    imageInput.addEventListener('change', (e) => {
        const file = e.target.files[0];
        if (file) {
            handleImageFile(file);
        }
    });

    function handleImageFile(file) {
        const reader = new FileReader();
        reader.onload = (e) => {
            selectedImageData = e.target.result;
            imagePreview.innerHTML = `<img src="${e.target.result}" alt="Preview">`;
            // Clear other inputs
            document.getElementById('url-input').value = '';
            document.getElementById('text-input').value = '';
            document.getElementById('file-preview').innerHTML = '';
            selectedFile = null;
        };
        reader.readAsDataURL(file);
    }

    // File upload
    const fileDropZone = document.getElementById('file-drop-zone');
    const fileInput = document.getElementById('file-input');
    const filePreview = document.getElementById('file-preview');
    let selectedFile = null;

    fileDropZone.addEventListener('click', () => fileInput.click());

    fileDropZone.addEventListener('dragover', (e) => {
        e.preventDefault();
        fileDropZone.classList.add('dragover');
    });

    fileDropZone.addEventListener('dragleave', () => {
        fileDropZone.classList.remove('dragover');
    });

    fileDropZone.addEventListener('drop', (e) => {
        e.preventDefault();
        fileDropZone.classList.remove('dragover');
        const file = e.dataTransfer.files[0];
        if (file) {
            handleFile(file);
        }
    });

    fileInput.addEventListener('change', (e) => {
        const file = e.target.files[0];
        if (file) {
            handleFile(file);
        }
    });

    function handleFile(file) {
        selectedFile = file;
        filePreview.innerHTML = `Selected: ${file.name}`;
        // Clear other inputs
        document.getElementById('url-input').value = '';
        document.getElementById('text-input').value = '';
        imagePreview.innerHTML = '';
        selectedImageData = null;
    }

    // Parse button
    const parseBtn = document.getElementById('parse-btn');
    const parseStatus = document.getElementById('parse-status');

    parseBtn.addEventListener('click', async () => {
        const restaurantName = document.getElementById('restaurant-name').value.trim();
        const serviceType = document.querySelector('input[name="service-type"]:checked').value;
        const urlInput = document.getElementById('url-input').value.trim();
        const textInput = document.getElementById('text-input').value.trim();

        if (!restaurantName) {
            showStatus('error', 'Please enter a restaurant name.');
            return;
        }

        if (!selectedImageData && !selectedFile && !urlInput && !textInput) {
            showStatus('error', 'Please provide a wine list via image, file, URL, or paste.');
            return;
        }

        showStatus('loading', 'Analyzing wine list... This may take a moment.');
        parseBtn.disabled = true;

        try {
            const formData = new FormData();
            formData.append('restaurant_name', restaurantName);
            formData.append('service_type', serviceType);

            if (selectedImageData) {
                formData.append('image_data', selectedImageData);
            } else if (selectedFile) {
                formData.append('file', selectedFile);
            } else if (urlInput) {
                formData.append('url', urlInput);
            } else if (textInput) {
                formData.append('text', textInput);
            }

            const response = await fetch('/api/parse', {
                method: 'POST',
                body: formData
            });

            const data = await response.json();

            if (!response.ok) {
                throw new Error(data.error || 'Failed to parse wine list');
            }

            showStatus('success', `Successfully parsed ${data.wines.length} wines for ${restaurantName}.`);

            // Display results
            displayParsedWines(data.wines, serviceType);

            // Clear inputs
            clearInputs();

        } catch (error) {
            showStatus('error', error.message);
        } finally {
            parseBtn.disabled = false;
        }
    });

    function showStatus(type, message) {
        parseStatus.className = `status ${type}`;
        parseStatus.textContent = message;
    }

    function clearInputs() {
        document.getElementById('url-input').value = '';
        document.getElementById('text-input').value = '';
        imagePreview.innerHTML = '';
        filePreview.innerHTML = '';
        selectedImageData = null;
        selectedFile = null;
    }

    function displayParsedWines(wines, serviceType) {
        const resultsSection = document.getElementById('parse-results');
        resultsSection.style.display = 'block';

        const tableId = serviceType === 'glass' ? 'glass-wines-table' : 'bottle-wines-table';
        const tbody = document.querySelector(`#${tableId} tbody`);

        // Add new wines to table
        wines.forEach(wine => {
            const row = document.createElement('tr');
            row.innerHTML = `
                <td>${wine.name || '-'}</td>
                <td>${wine.grape || '-'}</td>
                <td>${wine.country || '-'}</td>
                <td>${wine.region || '-'}</td>
                <td>${wine.price || '-'}</td>
            `;
            tbody.appendChild(row);
        });

        // Switch to appropriate tab
        const tabId = serviceType === 'glass' ? 'by-glass' : 'by-bottle';
        wineTabBtns.forEach(b => b.classList.remove('active'));
        wineTabContents.forEach(c => c.classList.remove('active'));
        document.querySelector(`[data-wine-tab="${tabId}"]`).classList.add('active');
        document.getElementById(tabId).classList.add('active');
    }

    // Load restaurants for dropdowns
    async function loadRestaurants() {
        try {
            const response = await fetch('/api/restaurants');
            const restaurants = await response.json();

            const featuredSelect = document.getElementById('featured-restaurant-select');
            const fullSelect = document.getElementById('full-restaurant-select');

            // Clear existing options
            featuredSelect.innerHTML = '<option value="">-- Select a Restaurant --</option>';
            fullSelect.innerHTML = '<option value="">-- Select a Restaurant --</option>';

            restaurants.forEach(restaurant => {
                const option1 = document.createElement('option');
                option1.value = restaurant.id;
                option1.textContent = restaurant.name;
                featuredSelect.appendChild(option1);

                const option2 = document.createElement('option');
                option2.value = restaurant.id;
                option2.textContent = restaurant.name;
                fullSelect.appendChild(option2);
            });
        } catch (error) {
            console.error('Error loading restaurants:', error);
        }
    }

    // Load featured wines (Pinot Noir & Chardonnay)
    document.getElementById('load-featured-btn').addEventListener('click', async () => {
        const restaurantId = document.getElementById('featured-restaurant-select').value;

        if (!restaurantId) {
            alert('Please select a restaurant.');
            return;
        }

        try {
            const response = await fetch(`/api/restaurants/${restaurantId}/featured`);
            const data = await response.json();

            document.getElementById('featured-restaurant-name').textContent = data.restaurant.name;

            // Display Pinot Noir
            const pinotTbody = document.querySelector('#pinot-noir-table tbody');
            pinotTbody.innerHTML = '';
            const noPinotMsg = document.getElementById('no-pinot-noir');

            if (data.pinot_noir.length > 0) {
                noPinotMsg.style.display = 'none';
                document.getElementById('pinot-noir-table').style.display = 'table';
                data.pinot_noir.forEach(wine => {
                    const row = document.createElement('tr');
                    row.innerHTML = `
                        <td>${wine.name || '-'}</td>
                        <td>${wine.grape || '-'}</td>
                        <td>${wine.country || '-'}</td>
                        <td>${wine.region || '-'}</td>
                        <td>${wine.price || '-'}</td>
                    `;
                    pinotTbody.appendChild(row);
                });
            } else {
                noPinotMsg.style.display = 'block';
                document.getElementById('pinot-noir-table').style.display = 'none';
            }

            // Display Chardonnay
            const chardTbody = document.querySelector('#chardonnay-table tbody');
            chardTbody.innerHTML = '';
            const noChardMsg = document.getElementById('no-chardonnay');

            if (data.chardonnay.length > 0) {
                noChardMsg.style.display = 'none';
                document.getElementById('chardonnay-table').style.display = 'table';
                data.chardonnay.forEach(wine => {
                    const row = document.createElement('tr');
                    row.innerHTML = `
                        <td>${wine.name || '-'}</td>
                        <td>${wine.grape || '-'}</td>
                        <td>${wine.country || '-'}</td>
                        <td>${wine.region || '-'}</td>
                        <td>${wine.price || '-'}</td>
                    `;
                    chardTbody.appendChild(row);
                });
            } else {
                noChardMsg.style.display = 'block';
                document.getElementById('chardonnay-table').style.display = 'none';
            }

            document.getElementById('featured-results').style.display = 'block';

        } catch (error) {
            console.error('Error loading featured wines:', error);
            alert('Error loading featured wines.');
        }
    });

    // Load full list with suppliers
    let currentFullRestaurantId = null;

    async function loadFullList(restaurantId) {
        const loadingDiv = document.getElementById('full-list-loading');
        const resultsDiv = document.getElementById('full-list-results');

        loadingDiv.style.display = 'block';
        resultsDiv.style.display = 'none';

        try {
            const response = await fetch(`/api/restaurants/${restaurantId}/wines/with-suppliers`);
            const data = await response.json();

            document.getElementById('full-restaurant-name').textContent = data.restaurant.name;
            renderFullWineTable(data.wines);

            loadingDiv.style.display = 'none';
            resultsDiv.style.display = 'block';

        } catch (error) {
            console.error('Error loading full list:', error);
            loadingDiv.style.display = 'none';
            alert('Error loading wine list with suppliers.');
        }
    }

    function renderFullWineTable(wines) {
        const tbody = document.querySelector('#full-wines-table tbody');
        tbody.innerHTML = '';

        wines.forEach(wine => {
            const row = document.createElement('tr');
            row.dataset.wineId = wine.id;
            row.innerHTML = `
                <td>${wine.name || '-'}</td>
                <td>${wine.grape || '-'}</td>
                <td>${wine.country || '-'}</td>
                <td>${wine.region || '-'}</td>
                <td>${wine.price || '-'}</td>
                <td class="editable-cell supplier-cell" data-field="supplier" data-wine-id="${wine.id}">${wine.supplier || '-'}</td>
                <td class="editable-cell distributor-cell" data-field="distributor" data-wine-id="${wine.id}">${wine.distributor || '-'}</td>
                <td class="action-cell">
                    <button class="btn-sm edit-btn" data-wine-id="${wine.id}" title="Edit supplier/distributor">Edit</button>
                </td>
            `;
            tbody.appendChild(row);
        });

        // Attach edit handlers
        tbody.querySelectorAll('.edit-btn').forEach(btn => {
            btn.addEventListener('click', (e) => {
                const wineId = e.target.dataset.wineId;
                const row = e.target.closest('tr');
                startEditing(row, wineId);
            });
        });
    }

    function startEditing(row, wineId) {
        const supplierCell = row.querySelector('.supplier-cell');
        const distributorCell = row.querySelector('.distributor-cell');
        const actionCell = row.querySelector('.action-cell');

        const currentSupplier = supplierCell.textContent === '-' ? '' : supplierCell.textContent;
        const currentDistributor = distributorCell.textContent === '-' ? '' : distributorCell.textContent;

        supplierCell.innerHTML = `<input type="text" class="inline-edit" value="${currentSupplier}">`;
        distributorCell.innerHTML = `<input type="text" class="inline-edit" value="${currentDistributor}">`;
        actionCell.innerHTML = `
            <button class="btn-sm save-btn" title="Save">Save</button>
            <button class="btn-sm cancel-btn" title="Cancel">Cancel</button>
        `;

        actionCell.querySelector('.save-btn').addEventListener('click', async () => {
            const newSupplier = supplierCell.querySelector('input').value.trim();
            const newDistributor = distributorCell.querySelector('input').value.trim();

            try {
                const response = await fetch(`/api/wines/${wineId}`, {
                    method: 'PUT',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        supplier: newSupplier || null,
                        distributor: newDistributor || null
                    })
                });
                const updated = await response.json();

                supplierCell.textContent = updated.supplier || '-';
                distributorCell.textContent = updated.distributor || '-';
                actionCell.innerHTML = `<button class="btn-sm edit-btn" data-wine-id="${wineId}" title="Edit supplier/distributor">Edit</button>`;
                actionCell.querySelector('.edit-btn').addEventListener('click', () => startEditing(row, wineId));
            } catch (error) {
                alert('Failed to save changes.');
            }
        });

        actionCell.querySelector('.cancel-btn').addEventListener('click', () => {
            supplierCell.textContent = currentSupplier || '-';
            distributorCell.textContent = currentDistributor || '-';
            actionCell.innerHTML = `<button class="btn-sm edit-btn" data-wine-id="${wineId}" title="Edit supplier/distributor">Edit</button>`;
            actionCell.querySelector('.edit-btn').addEventListener('click', () => startEditing(row, wineId));
        });
    }

    document.getElementById('load-full-list-btn').addEventListener('click', () => {
        const restaurantId = document.getElementById('full-restaurant-select').value;
        if (!restaurantId) {
            alert('Please select a restaurant.');
            return;
        }
        currentFullRestaurantId = restaurantId;
        loadFullList(restaurantId);
    });

    // Refresh all suppliers button
    document.getElementById('refresh-suppliers-btn').addEventListener('click', async () => {
        if (!currentFullRestaurantId) {
            alert('Please load a restaurant first.');
            return;
        }

        if (!confirm('This will re-lookup all supplier and distributor info from GPT. Continue?')) {
            return;
        }

        const loadingDiv = document.getElementById('full-list-loading');
        const resultsDiv = document.getElementById('full-list-results');

        loadingDiv.style.display = 'block';
        resultsDiv.style.display = 'none';

        try {
            const response = await fetch(`/api/restaurants/${currentFullRestaurantId}/refresh-suppliers`, {
                method: 'POST'
            });
            const data = await response.json();

            document.getElementById('full-restaurant-name').textContent = data.restaurant.name;
            renderFullWineTable(data.wines);

            loadingDiv.style.display = 'none';
            resultsDiv.style.display = 'block';
        } catch (error) {
            console.error('Error refreshing suppliers:', error);
            loadingDiv.style.display = 'none';
            alert('Error refreshing supplier information.');
        }
    });
});
