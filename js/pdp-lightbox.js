const gallery = document.querySelector('.seo-main .gallery');

if (gallery) {
    const photos = Array.from(gallery.querySelectorAll('img'));

    if (photos.length) {
        const dialog = document.createElement('dialog');
        dialog.className = 'property-lightbox';
        dialog.setAttribute('aria-label', 'Property photo viewer');

        const closeButton = document.createElement('button');
        closeButton.type = 'button';
        closeButton.className = 'lightbox-control lightbox-close';
        closeButton.setAttribute('aria-label', 'Close photo viewer');
        closeButton.textContent = '\u00d7';

        const previousButton = document.createElement('button');
        previousButton.type = 'button';
        previousButton.className = 'lightbox-control lightbox-previous';
        previousButton.setAttribute('aria-label', 'Previous photo');
        previousButton.textContent = '\u2039';

        const image = document.createElement('img');
        image.className = 'lightbox-image';

        const nextButton = document.createElement('button');
        nextButton.type = 'button';
        nextButton.className = 'lightbox-control lightbox-next';
        nextButton.setAttribute('aria-label', 'Next photo');
        nextButton.textContent = '\u203a';

        const caption = document.createElement('p');
        caption.className = 'lightbox-caption';
        caption.setAttribute('role', 'status');
        caption.setAttribute('aria-live', 'polite');

        dialog.append(closeButton, previousButton, image, nextButton, caption);
        document.body.appendChild(dialog);

        let currentIndex = 0;

        function showPhoto(index) {
            currentIndex = (index + photos.length) % photos.length;
            image.src = photos[currentIndex].currentSrc || photos[currentIndex].src;
            image.alt = photos[currentIndex].alt;
            caption.textContent = `Photo ${currentIndex + 1} of ${photos.length}`;
        }

        photos.forEach((photo, index) => {
            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'gallery-photo';
            button.setAttribute('aria-label', `View photo ${index + 1} of ${photos.length} fullscreen`);
            photo.parentNode.insertBefore(button, photo);
            button.appendChild(photo);
            button.addEventListener('click', () => {
                showPhoto(index);
                dialog.showModal();
            });
        });

        if (photos.length === 1) {
            previousButton.hidden = true;
            nextButton.hidden = true;
        }

        closeButton.addEventListener('click', () => dialog.close());
        previousButton.addEventListener('click', () => showPhoto(currentIndex - 1));
        nextButton.addEventListener('click', () => showPhoto(currentIndex + 1));
        dialog.addEventListener('click', event => {
            if (event.target === dialog) dialog.close();
        });
        dialog.addEventListener('keydown', event => {
            if (event.key === 'ArrowLeft' && photos.length > 1) {
                event.preventDefault();
                showPhoto(currentIndex - 1);
            } else if (event.key === 'ArrowRight' && photos.length > 1) {
                event.preventDefault();
                showPhoto(currentIndex + 1);
            }
        });
    }
}
