window.allPropertyData = [];
const csvUrl = "https://docs.google.com/spreadsheets/d/e/2PACX-1vSaVVVJKkYOYo7Gs1vXMme9mBWAEtQUGkFbB7wcL_n-IGGkFzzwvq2yxQgWKuhyZKe-J4tYza3yzLtO/pub?output=csv";
        
let currentLimit = 6;
let currentMarket = 'all'; 
let allPropertiesData = []; 

// Serve listing photos from this domain instead of hotlinking raw.githubusercontent.com
function localPhoto(url) {
    const u = String(url || '').trim();
    const m = u.match(/^https:\/\/raw\.githubusercontent\.com\/JKS-1234\/JongExpressProperty\/[^/]+\/photos\/(.+)$/);
    return m ? `photos/${m[1].replace(/:/g, '-')}` : u;
}

function slugify(value = '') {
    return String(value)
        .normalize('NFKC')
        .toLowerCase()
        .trim()
        .replace(/&/g, 'and')
        .replace(/[^a-z0-9]+/g, '-')
        .replace(/^-+|-+$/g, '') || 'property';
}

function getPropertyPageUrl(title, rowIndex) {
    const safeTitle = String(title || 'property').trim() || 'property';
    const baseSlug = slugify(safeTitle);
    let propertySlug = baseSlug;

    if (Number.isInteger(rowIndex) && Array.isArray(window.allPropertyData)) {
        const usedSlugs = new Set();
        window.allPropertyData.slice(0, rowIndex).forEach(row => {
            const previousTitle = String(row['Property Name'] || '').trim();
            if (!previousTitle) return;

            const previousBaseSlug = slugify(previousTitle);
            let previousSlug = previousBaseSlug;
            let suffix = 2;
            while (usedSlugs.has(previousSlug)) {
                previousSlug = `${previousBaseSlug}-${suffix}`;
                suffix++;
            }
            usedSlugs.add(previousSlug);
        });

        let suffix = 2;
        while (usedSlugs.has(propertySlug)) {
            propertySlug = `${baseSlug}-${suffix}`;
            suffix++;
        }
    }

    return `https://jongexpressproperty.online/property/${propertySlug}`;
}

function getYouTubeEmbedUrl(url) {
    if (!url || (!url.includes('youtube.com') && !url.includes('youtu.be'))) {
        return null;
    }
    let regExp = /^.*(youtu.be\/|v\/|u\/\w\/|embed\/|watch\?v=|\&v=)([^#\&\?]*).*/;
    let match = url.match(regExp);
    if (match && match[2].length === 11) {
        return `https://www.youtube.com/embed/${match[2]}`;
    }
    return null;
}

function setMarket(marketType, btnElement) {
    currentMarket = marketType;
    const tabs = document.querySelectorAll('.tab-btn');
    tabs.forEach(tab => tab.classList.remove('active'));
    btnElement.classList.add('active');
    resetAndFilter();
}

// Format raw Google Sheet prices cleanly and consistently (e.g. "RM 2 mil" -> "RM 2,000,000")
function formatPrice(rawPrice, status) {
    const s = String(rawPrice || '').trim();
    if (!s) return 'Price on Request';
    const match = s.match(/RM\s*([\d,]+(?:\.\d+)?)(?:\s*(million|mil|k)\b|\s*(m)\b(?!\s*\/))?/i);
    if (!match) return s;

    let num = parseFloat(match[1].replace(/,/g, ''));
    if (Number.isNaN(num)) return s;

    const suffix = (match[2] || match[3] || '').toLowerCase();
    if (suffix === 'm' || suffix === 'mil' || suffix === 'million') num *= 1000000;
    else if (suffix === 'k') num *= 1000;

    const hasDecimals = Math.abs(num - Math.round(num)) > 0.001;
    const formattedNum = num.toLocaleString('en-MY', {
        minimumFractionDigits: hasDecimals ? 2 : 0,
        maximumFractionDigits: hasDecimals ? 2 : 0
    });

    let prefix = s.slice(0, match.index).trim();
    if (/^(start\s+from|from)$/i.test(prefix)) {
        prefix = 'From ';
    } else if (prefix) {
        prefix = prefix.replace(/[:\-]+$/, '').trim() + ' · ';
    }

    const isRent = String(status || '').toLowerCase().includes('rent') || /per\s*month|\/\s*m(?:onth|o)?\b/i.test(s);
    return `${prefix}RM ${formattedNum}${isRent ? ' / month' : ''}`;
}

function escapeAttr(val) {
    return String(val || '').replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

function renderPropertyCatalog(data, isInitialLoad) {
    if (!Array.isArray(data) || !data.length) return;
    window.allPropertyData = data;
    allPropertiesData = data;
    const grid = document.querySelector('.property-grid');
    if (!grid) return;

    const spinner = document.getElementById('loading-spinner');
    if (spinner) {
        spinner.style.display = 'none';
    }

    const uniqueAreas = new Set();
    const uniqueTypes = new Set();
    const cardsHTML = [];

    data.forEach((row, index) => {
        const cleanName = String(row['Property Name'] || '').trim();
        if (!cleanName) return;

        let status = row['Status'] ? row['Status'].toLowerCase().trim() : 'sale';
        let rawType = row['Type'] ? row['Type'].trim() : '';
        let typeValue = rawType.toLowerCase();
        let rawArea = row['Area'] ? row['Area'].trim() : '';
        let areaValue = rawArea.toLowerCase();

        if (rawType) uniqueTypes.add(rawType);
        if (rawArea) uniqueAreas.add(rawArea);

        let isProject = (typeValue.includes('project') || typeValue.includes('developer')) ? 'true' : 'false';

        let badgeHTML = '';
        if (isProject === 'true') {
            badgeHTML = `<div class="badge-new">🏢 PROJECT</div>`;
        }

        let statusText = 'FOR SALE';
        let statusClass = 'status-sale';
        if (status.includes('rent')) {
            statusText = 'FOR RENT';
            statusClass = 'status-rent';
        } else if (status.includes('sold')) {
            statusText = 'SOLD';
            statusClass = 'status-sold';
        }
        let statusBadgeHTML = `<div class="status-badge ${statusClass}">${statusText}</div>`;

        let desc = row['The Good (Pros)'] || '';
        let beds = String(row['Room'] || row['room'] || row['Bedrooms'] || '').trim();
        let baths = String(row['Toilet'] || row['toilet'] || row['Bathrooms'] || '').trim();

        if (!beds || beds === '-') {
            let bedMatch = desc.match(/(\d+)\s*\+?\s*Bedroom/i);
            beds = bedMatch ? bedMatch[1] : '';
        }
        if (!baths || baths === '-') {
            let bathMatch = desc.match(/(\d+)\s*Bathroom/i);
            baths = bathMatch ? bathMatch[1] : '';
        }

        let amenityParts = [];
        if (beds) amenityParts.push(`🛏️ ${beds}`);
        if (baths) amenityParts.push(`🚿 ${baths}`);
        let amenitiesHTML = amenityParts.length
            ? `<div class="amenities-badge">${amenityParts.join(' &nbsp;|&nbsp; ')}</div>`
            : '';

        let firstImage = row['Image Name'] ? localPhoto(row['Image Name'].split(',')[0]) : '';
        let formattedPrice = formatPrice(row['Price'], status);

        cardsHTML.push(`
            <div class="property-card clickable-card" data-status="${escapeAttr(status)}" data-type="${escapeAttr(typeValue || 'all')}" data-area="${escapeAttr(areaValue || 'all')}" data-project="${isProject}" onclick="openModal(${index})">
                <div class="image-wrapper">
                    ${statusBadgeHTML}
                    ${badgeHTML}
                    ${amenitiesHTML}
                    <img src="${escapeAttr(firstImage)}" alt="${escapeAttr(cleanName)}" loading="lazy" decoding="async">
                </div>
                <div class="property-details">
                    <h3 class="price">${escapeAttr(formattedPrice)}</h3>
                    <p style="font-size: 1.05rem; color: #2d3748; margin-bottom: 5px; font-weight: 600;">${escapeAttr(cleanName)}</p>
                    <p style="color: #718096; font-size: 0.9rem; margin-bottom: 15px;">${escapeAttr(rawArea ? rawArea + ', Sarawak' : 'Miri, Sarawak')}</p>
                </div>
                <div style="padding: 0 20px 20px 20px; margin-top: auto;">
                    <button type="button" class="card-details-btn">View Details</button>
                </div>
            </div>
        `);
    });

    grid.innerHTML = cardsHTML.join('');

    const typeFilter = document.getElementById('typeFilter');
    const prevType = typeFilter ? typeFilter.value : 'all';
    if (typeFilter) {
        typeFilter.innerHTML = '<option value="all">All Types</option>' +
            Array.from(uniqueTypes).sort().map(typeName =>
                `<option value="${escapeAttr(typeName.toLowerCase())}">${escapeAttr(typeName)}</option>`
            ).join('');
        if (prevType) typeFilter.value = prevType;
    }

    const areaFilter = document.getElementById('areaFilter');
    const prevArea = areaFilter ? areaFilter.value : 'all';
    if (areaFilter) {
        areaFilter.innerHTML = '<option value="all">All Areas</option>' +
            Array.from(uniqueAreas).sort().map(areaName =>
                `<option value="${escapeAttr(areaName.toLowerCase())}">${escapeAttr(areaName)}</option>`
            ).join('');
        if (prevArea) areaFilter.value = prevArea;
    }

    const urlParams = new URLSearchParams(window.location.search);
    if (isInitialLoad) {
        const searchQuery = urlParams.get('q');
        if (searchQuery) {
            const searchBar = document.getElementById('searchBar');
            if (searchBar) searchBar.value = searchQuery;
        }
    }

    filterProperties();

    if (isInitialLoad) {
        const sharedPropertyId = urlParams.get('p');
        if (sharedPropertyId !== null && allPropertiesData[sharedPropertyId]) {
            openModal(sharedPropertyId);
        }
    }
}

let renderedPreloaded = false;
if (Array.isArray(window.PRELOADED_PROPERTY_DATA) && window.PRELOADED_PROPERTY_DATA.length > 0) {
    renderPropertyCatalog(window.PRELOADED_PROPERTY_DATA, true);
    renderedPreloaded = true;
}

if (typeof Papa !== 'undefined') {
    Papa.parse(csvUrl, {
        download: true,
        header: true,
        complete: function(results) {
            if (results && Array.isArray(results.data) && results.data.length > 0) {
                renderPropertyCatalog(results.data, !renderedPreloaded);
            }
        }
    });
}

// Map Chinese & Bahasa Malaysia property search phrases to English listing keywords/filters
const MULTILINGUAL_SEARCH_RULES = [
    // Status intents
    { re: /出售|卖屋|卖房|买房|买屋|买店|卖店|untuk\s+dijual|dijual|jual/g, status: 'sale' },
    { re: /出租|租房|租屋|租店|招租|untuk\s+disewa|disewa|sewa/g, status: 'rent' },
    // Property types
    { re: /店屋|店铺|商铺|商业|kedai|shoplot/g, terms: ['shoplot', 'commercial', 'shophouse'] },
    { re: /房子|屋子|住宅|住家|rumah/g, terms: ['house', 'terrace', 'semi detached', 'detached', 'bungalow', 'condo'] },
    { re: /半独立|semi[\s-]*d/g, terms: ['semi detached', 'semi-detached'] },
    { re: /独立屋|独立洋房|洋房|别墅|banglo/g, terms: ['detached', 'bungalow'] },
    { re: /排屋|teres/g, terms: ['terrace'] },
    { re: /公寓|套房|kondo/g, terms: ['condo', 'condominium', 'suites'] },
    { re: /仓库|货仓|工厂|厂房|gudang|kilang/g, terms: ['warehouse', 'factory', 'industrial'] },
    { re: /土地|地皮|农业地|工业地|tanah/g, terms: ['land'] },
    { re: /角头|角落|corner/g, terms: ['corner'] },
    { re: /中间|inter/g, terms: ['inter', 'intermediate'] },
    { re: /单层|setingkat/g, terms: ['single storey'] },
    { re: /双层|dua\s+tingkat/g, terms: ['double storey'] },
    { re: /三层|tiga\s+tingkat/g, terms: ['three storey', 'triple storey', '3 storey'] },
    { re: /底楼|楼下|tingkat\s+bawah/g, terms: ['ground floor'] },
    { re: /全家具|精装|家具|berperabot/g, terms: ['furnished'] },
    { re: /新屋|新楼盘|发展商|projek\s+baru/g, terms: ['brand new', 'project'] },
    // Miri Chinese place names (Krokop = 珠巴, Pujut = 埔奕)
    { re: /埔奕/g, terms: ['pujut'] },
    { re: /珠巴/g, terms: ['krokop'] },
    { re: /史纳丁|史纳汀|新纳丁/g, terms: ['senadin'] },
    { re: /柏迈再也|柏迈/g, terms: ['permyjaya', 'permy'] },
    { re: /罗东/g, terms: ['lutong'] },
    { re: /廉律/g, terms: ['riam'] },
    { re: /鲁洼/g, terms: ['luak'] },
    { re: /罗冰/g, terms: ['lopeng'] },
    { re: /卑尔骚/g, terms: ['piasau'] },
    { re: /滨海城/g, terms: ['marina'] },
    { re: /时代广场/g, terms: ['times square'] },
    { re: /富丽华/g, terms: ['boulevard'] },
    { re: /百利达/g, terms: ['pelita'] },
    { re: /东姑村/g, terms: ['taman tunku'] },
    { re: /海湾花园/g, terms: ['bayshore'] },
    { re: /东林/g, terms: ['eastwood'] },
    { re: /美里/g },
];

function parseMultilingualQuery(raw) {
    let remaining = String(raw || '').toLowerCase().trim();
    if (!remaining) return { impliedStatus: null, termGroups: [], leftover: '' };

    let impliedStatus = null;
    const termGroups = [];
    MULTILINGUAL_SEARCH_RULES.forEach(rule => {
        if (rule.re.test(remaining)) {
            if (rule.status) impliedStatus = rule.status;
            if (rule.terms) termGroups.push(rule.terms);
            remaining = remaining.replace(rule.re, ' ');
        }
        rule.re.lastIndex = 0;
    });
    const leftover = remaining.replace(/\s+/g, ' ').trim();
    return { impliedStatus, termGroups, leftover };
}

function filterProperties() {
    const statusVal = document.getElementById('statusFilter') ? document.getElementById('statusFilter').value : 'all';
    const typeVal = document.getElementById('typeFilter') ? document.getElementById('typeFilter').value : 'all';
    const areaVal = document.getElementById('areaFilter') ? document.getElementById('areaFilter').value : 'all';
    const searchVal = document.getElementById('searchBar') ? document.getElementById('searchBar').value.toLowerCase().trim() : '';
    const parsed = parseMultilingualQuery(searchVal);
    
    const cards = document.querySelectorAll('.property-card');
    let matchedCount = 0;
    let visibleCount = 0;
    
    cards.forEach(card => {
        const cardStatus = card.getAttribute('data-status') || '';
        const matchStatus = (statusVal === 'all' || cardStatus === statusVal);
        const matchType = (typeVal === 'all' || card.getAttribute('data-type') === typeVal);
        const matchArea = (areaVal === 'all' || card.getAttribute('data-area') === areaVal);
        const isProjectCard = card.getAttribute('data-project');
        const matchMarket = (currentMarket === 'all') || 
                            (currentMarket === 'project' && isProjectCard === 'true') || 
                            (currentMarket === 'subsale' && isProjectCard === 'false');
        
        const cardText = (card.innerText + ' ' + (card.getAttribute('data-type') || '') + ' ' + (card.getAttribute('data-area') || '')).toLowerCase();
        let matchSearch = true;
        if (searchVal !== '') {
            if (cardText.includes(searchVal)) {
                matchSearch = true;
            } else if (parsed.impliedStatus || parsed.termGroups.length > 0) {
                const statusOk = !parsed.impliedStatus || cardStatus.includes(parsed.impliedStatus);
                const groupsOk = parsed.termGroups.every(group => group.some(t => cardText.includes(t)));
                const leftoverOk = !parsed.leftover || parsed.leftover.split(' ').every(tok => cardText.includes(tok));
                matchSearch = statusOk && groupsOk && leftoverOk;
            } else {
                matchSearch = false;
            }
        }
        
        if (matchStatus && matchType && matchArea && matchSearch && matchMarket) {
            matchedCount++;
            if (matchedCount <= currentLimit) {
                card.style.display = 'block';
                visibleCount++;
            } else {
                card.style.display = 'none';
            }
        } else {
            card.style.display = 'none';
        }
    });

    // Update the iProperty-style counter (e.g. "Showing 4 of 28 properties")
    const visibleElem = document.getElementById('visible-count');
    const totalElem = document.getElementById('total-count');
    if (visibleElem && totalElem) {
        visibleElem.innerText = visibleCount;
        totalElem.innerText = matchedCount;
    }

    // Toggle the "Load More" button
    const loadMoreBtn = document.getElementById('loadMoreBtn');
    if (loadMoreBtn) {
        loadMoreBtn.style.display = (matchedCount > currentLimit) ? 'block' : 'none';
    }

    // Toggle "No Results" message
    const noResultsMsg = document.getElementById('no-results-message');
    if (noResultsMsg) {
        noResultsMsg.style.display = (matchedCount === 0) ? 'block' : 'none';
    }
}

function resetAndFilter() { currentLimit = 6; filterProperties(); }
function showMoreListings() { currentLimit += 6; filterProperties(); }

// --- Detail Modal Functions Restored ---
function openModal(index) {
    let row = allPropertiesData[index];
    if(!row) return;

    let title = String(row['Property Name'] || '').trim();
    let address = row['Area'] ? `${row['Area'].trim()}, Sarawak` : 'Miri, Sarawak';
    let typeValue = row['Type'] ? row['Type'].trim() : 'Property';
    let priceStr = formatPrice(row['Price'], row['Status']);
    let rawDesc = row['The Good (Pros)'] ? String(row['The Good (Pros)']) : '';
    let mainImg = row['Image Name'] ? localPhoto(row['Image Name'].split(',')[0]) : 'https://images.unsplash.com/photo-1560518883-ce09059eeffa?auto=format&fit=crop&w=600&q=80';
    
    document.getElementById('modal-title').innerText = title;
    document.getElementById('modal-address').innerText = address;
    document.getElementById('modal-price').innerText = priceStr;
    
    let furnishingMatch = rawDesc.match(/(fully furnished|partially furnished|partly furnished|unfurnished)/i);
    let furnishing = furnishingMatch ? furnishingMatch[1].replace(/(^\w|\s\w)/g, m => m.toUpperCase()) : 'Unspecified';
    document.getElementById('modal-details-checkmarks').innerHTML = `<div class="detail-item-check">${typeValue}</div><div class="detail-item-check">${furnishing}</div>`;
    
    let listHTML = '';
    rawDesc.split('\n').forEach(line => {
        let cleanLine = line.trim();
        if (cleanLine.startsWith('-')) cleanLine = cleanLine.substring(1).trim(); 
        if (cleanLine.length > 2) listHTML += `<li>${cleanLine}</li>`;
    });
    document.getElementById('modal-description-list').innerHTML = listHTML;

    document.getElementById('modal-main-img').src = mainImg;
    
    let videoLink = row['Video Link'] ? row['Video Link'].trim() : '';
    let videoHTML = '';
    if (videoLink) {
        let ytEmbed = getYouTubeEmbedUrl(videoLink);
        if (ytEmbed) {
            videoHTML = `<div class="video-container"><iframe src="${ytEmbed}" allowfullscreen></iframe></div>`;
        } else {
            videoHTML = `<a href="${videoLink}" class="video-btn" target="_blank">🎬 Watch Video Tour</a>`;
        }
    }
    document.getElementById('modal-video').innerHTML = videoHTML;

    // Enhanced WhatsApp message with property details
    const whatsappMessage = `Hi Jong, I'm interested in this property:\n\n📍 ${title}\n💰 ${priceStr}\n📍 ${address}\n\nPlease tell me more details and arrange a viewing!`;
    document.getElementById('modal-whatsapp').href = `https://wa.me/60169242000?text=${encodeURIComponent(whatsappMessage)}`;
    document.getElementById('modal-listing-link').href = getPropertyPageUrl(title, index);
    
    document.getElementById('modal-share-btn').onclick = function() {
        shareListing(title, index, priceStr, address);
    };

    // Trigger the similar properties engine
    renderSimilarProperties(row['Area'] || 'Miri', row['Type'] || 'Property', title);

    document.getElementById('property-modal').style.display = 'block';
    document.body.classList.add('modal-open');
}

function closeModal() { 
    document.getElementById('property-modal').style.display = 'none';
    document.body.classList.remove('modal-open');
}

function openFullscreenImage() {
    let currentSrc = document.getElementById('modal-main-img').src;
    document.getElementById('fullscreen-img').src = currentSrc;
    document.getElementById('fullscreen-zoom').style.display = 'block';
}

function closeFullscreenImage() { 
    document.getElementById('fullscreen-zoom').style.display = 'none'; 
}

// Enhanced share function that opens WhatsApp with property details
function shareListing(title, index, price, address) {
    // Primary method: Share via native Web Share API with WhatsApp fallback
    const propertyUrl = getPropertyPageUrl(title, index);
    const shareMessage = `Check out this property listing!\n\n📍 ${title}\n💰 ${price}\n📍 ${address}\n\n🔗 ${propertyUrl}`;
    
    if (navigator.share) {
        // Use native share (includes WhatsApp option on mobile)
        navigator.share({
            title: title,
            text: shareMessage,
            url: propertyUrl,
        }).catch((error) => {
            // If share cancelled, fall back to WhatsApp
            fallbackShareToWhatsApp(shareMessage);
        });
    } else {
        // No native share API: open WhatsApp directly
        fallbackShareToWhatsApp(shareMessage);
    }
}

// Fallback function to share directly to WhatsApp
function fallbackShareToWhatsApp(message) {
    const whatsappUrl = `https://wa.me/?text=${encodeURIComponent(message)}`;
    window.open(whatsappUrl, '_blank');
}

// Click outside overlay listener
window.onclick = function(event) {
    let modal = document.getElementById('property-modal');
    let zoom = document.getElementById('fullscreen-zoom');
    if (event.target == modal) {
        closeModal();
    }
    if (event.target == zoom) {
        closeFullscreenImage();
    }
};

document.addEventListener('keydown', function(event) {
    if (event.key !== 'Escape') return;
    let zoom = document.getElementById('fullscreen-zoom');
    let modal = document.getElementById('property-modal');
    if (zoom && zoom.style.display === 'block') {
        closeFullscreenImage();
    } else if (modal && modal.style.display === 'block') {
        closeModal();
    }
});

// Resets all search bars and dropdowns, then reloads the grid
function clearAllFilters() {
    // Reset the text and dropdowns
    document.getElementById('searchBar').value = '';
    document.getElementById('statusFilter').value = 'all';
    document.getElementById('typeFilter').value = 'all';
    document.getElementById('areaFilter').value = 'all';
    document.querySelectorAll('.quick-tag-btn.active').forEach(btn => btn.classList.remove('active'));
    
    // Resets the top market tabs back to "All Listings"
    currentMarket = 'all';
    const tabs = document.querySelectorAll('.tab-btn');
    tabs.forEach(tab => tab.classList.remove('active'));
    if(tabs.length > 0) tabs[0].classList.add('active'); 

    // Run the filter function to show all properties again
    resetAndFilter();
}

// Function for one-click tag searches (e.g. clicking 'Pujut')
function quickSearch(keyword, btnEl) {
    const searchBar = document.getElementById('searchBar');
    if (!searchBar) return;
    searchBar.value = keyword;

    document.querySelectorAll('.quick-tag-btn').forEach(btn => {
        btn.classList.toggle('active', btn === btnEl || btn.textContent.trim().toLowerCase() === keyword.toLowerCase());
    });
    
    // Also update the browser URL query so people can share the search link!
    const newUrl = window.location.pathname + '?q=' + encodeURIComponent(keyword);
    window.history.replaceState(null, '', newUrl);
    
    resetAndFilter();

    // Smooth scroll straight down to the results
    document.querySelector('.property-grid').scrollIntoView({ behavior: 'smooth' });
}

// --- Custom AI Chatbot Logic ---
function toggleChat() {
    const chatWindow = document.getElementById('chat-window');
    chatWindow.style.display = chatWindow.style.display === 'none' ? 'flex' : 'none';
}

async function sendMessage() {
    const input = document.getElementById('chat-input');
    const msgText = input.value.trim();
    if (!msgText) return;

    const msgBox = document.getElementById('chat-messages');
    
    // 1. Instantly display the user's message
    msgBox.innerHTML += `<div class="user-msg">${msgText}</div>`;
    input.value = '';
    msgBox.scrollTop = msgBox.scrollHeight;

    // 2. Instantly display the "Typing..." animation
    const typingId = 'typing-' + Date.now();
    msgBox.innerHTML += `<div id="${typingId}" class="bot-msg" style="font-style: italic; color: #a0aec0; background: transparent; border: 1px solid #e2e8f0;">🤖 Jong's AI is typing...</div>`;
    msgBox.scrollTop = msgBox.scrollHeight;

    // YOUR MAKE.COM WEBHOOK URL:
    const makeWebhookUrl = 'https://hook.eu1.make.com/dehy3kvt2y8tyecybk9vkpqrn330g45b';

    try {
        const response = await fetch(makeWebhookUrl, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ message: msgText })
        });
        const data = await response.text(); 
        
        // 3. Delete the "Typing..." indicator once the real answer arrives
        const typingElement = document.getElementById(typingId);
        if (typingElement) typingElement.remove();
        
        // 4. Display the final AI response
        msgBox.innerHTML += `<div class="bot-msg">${data}</div>`;
        msgBox.scrollTop = msgBox.scrollHeight;
    } catch (error) {
        // Remove typing indicator on error
        const typingElement = document.getElementById(typingId);
        if (typingElement) typingElement.remove();
        
        msgBox.innerHTML += `<div class="bot-msg">Sorry, the system is busy. Please WhatsApp Jong directly!</div>`;
    }
}

// --- "Similar Properties" Recommendation Engine ---
function renderSimilarProperties(currentArea, currentType, currentName) {
    const similarGrid = document.getElementById('similar-grid');
    const similarSection = document.getElementById('similar-properties-section');
    if (!similarGrid || !similarSection) return;
    
    similarGrid.innerHTML = ''; // Clear old recommendations
    let similarMatches = [];
    
    if (window.allPropertyData) {
        similarMatches = window.allPropertyData.filter(row => {
            if (!row['Property Name']) return false;
            // Don't recommend the exact same house they are already looking at
            if (row['Property Name'] === currentName) return false; 
            
            // Find a match based on identical Area OR identical Type
            let rowArea = row['Area'] ? row['Area'].toLowerCase().trim() : '';
            let rowType = row['Type'] ? row['Type'].toLowerCase().trim() : '';
            
            return (rowArea === currentArea.toLowerCase() || rowType === currentType.toLowerCase());
        });
    }
    
    // Grab only the top 3 matches
    similarMatches = similarMatches.slice(0, 3);
    
    if (similarMatches.length === 0) {
        similarSection.style.display = 'none'; // Hide if no matches exist
        return;
    }
    
    similarSection.style.display = 'block';
    
    similarMatches.forEach(row => {
        // Create a mini-card for the similar property
        const similarPropertyName = String(row['Property Name'] || '').trim();
        const similarPrice = formatPrice(row['Price'], row['Status']);
        const similarWhatsappMsg = `Hi Jong, I'm interested in this property: ${similarPropertyName}`;
        const propertyIndex = window.allPropertyData.indexOf(row);
        let card = `
            <div class="similar-card">
                <img src="${escapeAttr(localPhoto(String(row['Image Name'] || '').split(',')[0]))}" alt="${escapeAttr(similarPropertyName)}" loading="lazy" decoding="async">
                <div class="similar-card-body">
                    <h4>${escapeAttr(similarPropertyName)}</h4>
                    <p>${escapeAttr(similarPrice)}</p>
                    <a href="https://wa.me/60169242000?text=${encodeURIComponent(similarWhatsappMsg)}" target="_blank" rel="noopener noreferrer">💬 Inquire</a>
                    <a class="listing-link" href="${getPropertyPageUrl(similarPropertyName, propertyIndex)}">🔗 View Listing</a>
                </div>
            </div>
        `;
        similarGrid.innerHTML += card;
    });
}

// --- Smart Mobile Header Logic ---
let lastScrollTop = 0;
const header = document.querySelector('header');

// Only run this if a header actually exists on the page
if (header) {
    window.addEventListener('scroll', function() {
        let scrollTop = window.pageYOffset || document.documentElement.scrollTop;
        
        // Calculate the total scrollable height of the document
        let scrollHeight = document.documentElement.scrollHeight;
        let clientHeight = document.documentElement.clientHeight;
        
        // ONLY trigger the hide/show logic if the page is long enough to actually scroll
        if (scrollHeight > clientHeight + 100) {
            if (scrollTop > lastScrollTop && scrollTop > 60) {
                // Scrolling down: Hide the header
                header.classList.add('header-hidden');
            } else {
                // Scrolling up (or at the very top): Show the header
                header.classList.remove('header-hidden');
            }
        }
        
        lastScrollTop = scrollTop <= 0 ? 0 : scrollTop; 
    }, false);
}
