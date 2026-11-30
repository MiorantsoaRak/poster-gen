"""New creation paths, attachment edits, kit and branching through the real browser/API (stub images)."""
import re
import sys
from uuid import uuid4
from playwright.sync_api import expect
import free_creation_browser as free

OUT = free.smoke.ROOT / 'outputs/unified-creation'


def walk(browser, width, data):
    ctx, page, errors = free.open_free(browser, width)
    try:
        expect(page.get_by_role('button', name='Message', exact=True)).to_have_count(0)
        # R-UNIFIED-09: twelve photos; the thirteenth is refused by name and none becomes the style model.
        colours = ('red', 'green', 'blue', 'gold', 'purple', 'orange', 'pink', 'brown', 'navy', 'teal', 'olive', 'maroon', 'gray')
        page.get_by_label('Photos à joindre').set_input_files([free.file(f'{colour}.png', colour) for colour in colours])
        expect(page.locator('.tray .pic')).to_have_count(12)
        expect(page.locator('.tray .pic-role.inspiration')).to_have_count(0)
        expect(page.locator('.composer [role=alert]')).to_have_text('Douze photos, un modèle de style et un logo au plus.')
        expect(page.locator('.tray .pic[aria-busy]')).to_have_count(0, timeout=30000)
        page.get_by_role('button', name='Retirer cette image').first.click()
        expect(page.locator('.composer [role=alert]')).to_have_count(0)  # the limit's sentence leaves with the image
        page.get_by_label('Photos à joindre').set_input_files(free.file('gray.png', 'gray'))
        expect(page.locator('.tray .pic')).to_have_count(12)
        expect(page.locator('.tray .pic[aria-busy]')).to_have_count(0)
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        page.screenshot(path=str(OUT / f'twelve-{width}.png'))
        long = 'Douze produits sur une seule affiche, rangés en trois lignes de quatre, sans aucun prix ni promotion.'
        free.say(page, long).get_by_role('button', name='Lancer la génération').click()
        expect(page.get_by_role('log')).to_contain_text('Version 1 prête.', timeout=30000)
        twelve = page.request.get(free.smoke.ORIGIN + '/api/free-creations/' + page.url.split('#libre-')[1]).json()
        assert len(twelve['photos']) == 12 and twelve['document']['reference'] is None
        assert twelve['document']['offer']['title'] == long[:100]
        # The review shows the twelve originals, and names an identity only when one was used.
        page.get_by_role('log').get_by_role('button', name='Vérifier', exact=True).click()
        review = page.get_by_role('dialog', name='Vérifier votre affiche')
        expect(review.locator('.file-originals img')).to_have_count(12)
        expect(review.get_by_text('Identité utilisée')).to_have_count(0)
        review.get_by_role('button', name='Fermer').click()
        # « Modifications » holds a long request without scrolling sideways.
        free.say(page, long + ' Fond plus clair.').get_by_role('button', name='Lancer la génération').click()
        expect(page.get_by_role('log')).to_contain_text('Version 2 prête.', timeout=30000)
        assert page.locator('.chat-side').evaluate('e => e.scrollWidth <= e.clientWidth')
        page.goto(free.smoke.ORIGIN + '/#libre')
        expect(page.locator('.chat .hello-q')).to_be_visible()
        page.get_by_label('Votre message').fill('Mon brouillon reste ici')
        page.get_by_role('button', name='Pas à pas', exact=True).click()
        expect(page.get_by_role('heading', name='Préparons votre affiche')).to_be_visible()
        expect(page.locator('.tool-cost')).to_have_count(0)  # nothing can be sent while the three fields are open
        page.get_by_label('Que voulez-vous annoncer ?').fill('Une ouverture de boutique')
        page.get_by_label('Textes et prix à écrire').fill('Bienvenue à Tana')
        page.get_by_label('Quel style souhaitez-vous ?').fill('Papier crème, typographie noire')
        page.screenshot(path=str(OUT / f'guided-{width}.png'))
        if width < 600:
            page.set_viewport_size({'width': 360, 'height': 850})
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        page.get_by_role('button', name='Libre', exact=True).click()
        expect(page.get_by_label('Votre message')).to_have_value('Mon brouillon reste ici')
        page.get_by_role('button', name='Pas à pas', exact=True).click()
        expect(page.get_by_label('Que voulez-vous annoncer ?')).to_have_value('Une ouverture de boutique')
        page.get_by_role('button', name='Préparer ma demande').focus()
        page.keyboard.press('Enter')
        expect(page.get_by_label('Votre message')).to_have_value(re.compile('Bienvenue à Tana'))
        # The prepared request leads back to its three fields; the Libre examples would replace it.
        expect(page.locator('.chat .hello-q')).to_have_text('Relisez votre demande')
        assert page.get_by_label('Votre message').evaluate('e => e.scrollHeight <= e.clientHeight + 2')  # read whole
        expect(page.get_by_role('button', name='Annoncer une ouverture')).to_have_count(0)
        page.get_by_role('button', name='Modifier les étapes').click()
        expect(page.get_by_label('Textes et prix à écrire')).to_have_value('Bienvenue à Tana')
        page.get_by_role('button', name='Préparer ma demande').click()
        expect(page.get_by_label('Votre message')).to_have_value(re.compile('Bienvenue à Tana'))
        expect(page.locator('.free-options')).to_have_count(0)  # no folded panel in the composer any more
        profile = page.request.get(free.smoke.ORIGIN + '/api/shop-profile').json()
        response = page.request.put(free.smoke.ORIGIN + '/api/shop-profile', data={
            'name': 'Boutique Tana', 'contact': '034 00 000 00', 'logo_asset': None, 'lines': []},
            headers={'Origin': free.smoke.ORIGIN, 'X-Affiche-Bundle': str(free.smoke.BUNDLE), 'Idempotency-Key': str(uuid4()), 'If-Match': f'"{profile["revision"]}"'})
        assert response.ok, response.text()
        # Reload obtains the latest kit. Test drafts separately above; ordinary navigation need not persist unsent text.
        page.reload()
        page.get_by_role('button', name='Libre', exact=True).click()
        page.get_by_role('button', name='Boutique', exact=True).click()
        page.get_by_label('Utiliser mon kit boutique').check()
        shop = page.get_by_role('group', name='Identité de la boutique')
        expect(shop).to_contain_text('Boutique Tana')
        # The panel floats over the conversation: it moves nothing, and nothing scrolls sideways or behind it.
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        page.screenshot(path=str(OUT / f'boutique-{width}.png'))
        page.get_by_role('button', name='Ajouter un logo', exact=True).click()
        page.get_by_label('Photos à joindre').set_input_files(free.file('logo.png', 'purple'))
        expect(page.locator('.pic-role.logo')).to_be_visible()
        expect(page.locator('.tray .pic[aria-busy]')).to_have_count(0)
        page.get_by_role('button', name='Ajouter des photos', exact=True).click()
        page.get_by_label('Photos à joindre').set_input_files(free.file('product.png', 'blue'))
        expect(page.locator('.tray .pic[aria-busy]')).to_have_count(0)
        page.get_by_role('button', name='Modèle', exact=True).click()
        page.get_by_role('button', name='Joindre une affiche modèle', exact=True).click()
        page.get_by_label('Photos à joindre').set_input_files(free.file('reference.png', 'gold'))
        expect(page.locator('.tray .pic[aria-busy]')).to_have_count(0)
        page.get_by_role('button', name='Modèle', exact=True).click()
        page.get_by_label('Utiliser ce modèle pour').select_option('style')
        # A model removed by its thumbnail's cross is gone, whatever was chosen for it before (the walk of 2026-11-30).
        page.locator('.composer > .tray .pic').filter(has=page.locator('.pic-role.inspiration')).get_by_role('button', name='Retirer cette image').click()
        expect(page.locator('.composer .tray .inspiration')).to_have_count(0)
        page.get_by_role('button', name='Modèle', exact=True).click()
        expect(page.get_by_label('Utiliser ce modèle pour')).to_have_count(0)
        page.get_by_role('button', name='Joindre une affiche modèle', exact=True).click()
        page.get_by_label('Photos à joindre').set_input_files(free.file('reference.png', 'gold'))
        expect(page.locator('.tray .pic[aria-busy]')).to_have_count(0)
        page.get_by_role('button', name='Modèle', exact=True).click()
        page.get_by_label('Utiliser ce modèle pour').select_option('style')
        if page.get_by_label('Mes modèles').count():  # an attached model is none of the saved ones
            expect(page.get_by_label('Mes modèles')).to_have_value('')
        page.screenshot(path=str(OUT / f'attachments-{width}.png'))
        page.keyboard.press('Escape')
        expect(page.get_by_role('group', name='Modèle de style')).to_have_count(0)
        expect(page.get_by_role('button', name='Modèle', exact=True)).to_be_focused()
        free.say(page, 'Affiche de bienvenue. Aucun prix.').get_by_role('button', name='Lancer la génération').click()
        expect(page.get_by_role('log')).to_contain_text('Version 1 prête.', timeout=30000)
        id = page.url.split('#libre-')[1]
        url = free.smoke.ORIGIN + '/api/free-creations/' + id
        first = page.request.get(url).json()
        assert first['document']['reference_mode'] == 'style' and first['document']['reference']
        assert first['document']['identity']['name'] == 'Boutique Tana'
        assert first['document']['identity']['logo'] and len(first['photos']) == 1
        stale = ctx.new_page()
        stale.route('**/api/free-creations/' + id, lambda route: route.fulfill(json=first))
        stale.goto(free.smoke.ORIGIN + '/#libre-' + id)
        expect(stale.get_by_role('log')).to_contain_text('Version 1 prête.')
        expect(page.locator('.composer .tray .pic')).to_have_count(3)  # the kept photo, the model and the logo, in one strip
        page.get_by_role('button', name='Retirer cette photo', exact=True).click()
        page.get_by_role('button', name='Ne pas utiliser ce logo').click()
        page.get_by_role('button', name='Ajouter des photos', exact=True).click()
        page.get_by_label('Photos à joindre').set_input_files(free.file('replacement.png', 'red'))
        expect(page.locator('.tray .pic[aria-busy]')).to_have_count(0)

        free.say(page, 'Utilise la nouvelle photo, sans logo.').get_by_role('button', name='Lancer la génération').click()
        expect(page.get_by_role('log')).to_contain_text('Version 2 prête.', timeout=30000)
        second = page.request.get(url).json()
        assert second['photos'] != first['photos'] and second['document']['identity']['logo'] is None
        before = page.request.get(free.smoke.ORIGIN + '/api/balance').json()['available']
        dialog = free.say(stale, 'Une modification depuis un onglet ancien')
        stale.unroute('**/api/free-creations/' + id)
        dialog.get_by_role('button', name='Lancer la génération').click()
        expect(stale.locator('.composer [role=alert]')).to_contain_text('Une version plus récente existe')
        expect(stale.get_by_label('Votre message')).to_have_value('Une modification depuis un onglet ancien')
        assert page.request.get(free.smoke.ORIGIN + '/api/balance').json()['available'] == before
        stale.close()

        page.get_by_role('button', name='Repartir de cette version', exact=True).first.click()
        expect(page.locator('.composer')).to_contain_text('Correction à partir de la version 1')
        free.say(page, 'Un fond plus clair.').get_by_role('button', name='Lancer la génération').click()
        expect(page.get_by_role('log')).to_contain_text('Version 3 prête.', timeout=30000)
        third = page.request.get(url).json()
        assert third['photos'] == first['photos']
        assert third['document']['identity'] == first['document']['identity']
        assert third['turns'][-1]['base_render_id'] == first['document']['render_id']
        page.screenshot(path=str(OUT / f'branch-{width}.png'))
        page.emulate_media(reduced_motion='reduce')
        assert page.locator('.free-result').first.evaluate('e => getComputedStyle(e).animationName') == 'none'
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        # Existing product documents remain accessible through their old Message links.
        headers = {'Origin': free.smoke.ORIGIN, 'X-Affiche-Bundle': str(free.smoke.BUNDLE)}
        def post(path, body):
            response = page.request.post(free.smoke.ORIGIN + path, data=body,
                                         headers={**headers, 'Idempotency-Key': str(uuid4())})
            assert response.ok, response.text()
            return response.json()
        product = post('/api/product-inputs', {'name': 'JBL', 'variant': 'Conforme à la photo', 'photo_assets': first['photos']})
        legacy = post('/api/creations', {'input_id': product['id'], 'offer': {'title': 'Ancienne affiche', 'price_ar': 120000},
                                      'brand_selection': {'logo': False, 'shop_name': False, 'contact': False}})
        page.goto(free.smoke.ORIGIN + '/#message-' + legacy['id'])
        page.wait_for_url('**/#' + legacy['id'])
        expect(page.locator('.poster-title')).to_have_text('Ancienne affiche')
        page.get_by_role('tab', name='Style', exact=True).click()
        page.get_by_role('button', name='Générer l’affiche', exact=True).click()
        page.get_by_role('button', name='Lancer la génération', exact=True).click()
        expect(page.get_by_role('heading', name='Vérifier votre affiche')).to_be_visible(timeout=30000)
        page.locator('.final-preview').get_by_role('button', name='Corriger l’affiche').click()
        page.get_by_role('tab', name='Réglages', exact=True).click()
        layer_picker = page.get_by_role('group', name='Élément à régler', exact=True)
        if layer_picker.count():
            layer_picker.get_by_role('button', name='Scène', exact=True).click()
        for name in ('Zoom', 'Position horizontale', 'Position verticale', 'Déplacer les éléments', 'Position X', 'Position Y', 'Largeur', 'Hauteur'):
            expect(page.get_by_label(name, exact=True)).to_have_count(0)
        expect(page.get_by_text('Cadrage de l’image complète', exact=True)).to_have_count(0)
        canvas = page.locator('.stage .poster-canvas')
        expect(canvas).to_have_attribute('role', 'img')
        expect(canvas).not_to_have_attribute('tabindex', '0')
        endpoint = free.smoke.ORIGIN + '/api/creations/' + legacy['id']
        before_controls = page.request.get(endpoint).json()
        canvas.dispatch_event('keydown', {'key': 'ArrowRight', 'bubbles': True})
        page.get_by_label('Ajustement de la scène', exact=True).fill('Une lumière plus chaude')
        page.screenshot(path=str(OUT / f'legacy-adjustment-{width}.png'))
        page.get_by_role('button', name='Ajuster la scène', exact=True).click()
        adjustment = page.get_by_role('dialog', name='Ajuster la scène ?')
        expect(adjustment).to_be_visible()
        adjustment.get_by_role('button', name='Annuler', exact=True).click()
        assert page.request.get(endpoint).json()['document'] == before_controls['document']
        # A kit card actually seeds the new free composer, instead of changing an obsolete editor default.
        page.goto(free.smoke.ORIGIN + '/#styles')
        page.locator('.look-card').first.click()
        page.get_by_role('button', name='Créer une affiche avec ce style').click()
        page.wait_for_url('**/#libre')
        field = page.get_by_label('Votre message')
        expect(field).to_have_value(re.compile('Direction visuelle'))
        assert field.evaluate('e => e.scrollHeight <= e.clientHeight + 2')  # the seeded request is shown whole, on a phone too
        # The poster's title is what is announced, not the form's label.
        free.say(page, field.input_value() + 'Ouverture samedi').get_by_role('button', name='Lancer la génération').click()
        expect(page.get_by_role('log')).to_contain_text('Version 1 prête.', timeout=30000)
        seeded = page.request.get(free.smoke.ORIGIN + '/api/free-creations/' + page.url.split('#libre-')[1]).json()
        assert seeded['document']['offer']['title'] == 'Ouverture samedi', seeded['document']['offer']
        # R-UNIFIED-11: the format is chosen before the first image, kept after it, and decides what the Page takes.
        def made(format, words):
            page.goto(free.smoke.ORIGIN + '/#libre')
            page.get_by_label('Format de l’affiche').select_option(format)
            free.say(page, words).get_by_role('button', name='Lancer la génération').click()
            expect(page.get_by_role('log')).to_contain_text('Version 1 prête.', timeout=30000)
            expect(page.get_by_label('Format de l’affiche')).to_have_count(0)
            id = page.url.split('#libre-')[1]
            state = page.request.get(free.smoke.ORIGIN + '/api/free-creations/' + id).json()
            assert state['document']['primary_format'] == format
            page.get_by_role('log').get_by_role('button', name='Vérifier', exact=True).click()
            return id, page.get_by_role('dialog', name='Vérifier votre affiche')
        story, review = made('story', 'Une story pour samedi')
        expect(review).to_contain_text('1080 × 1920 px')
        shape = review.locator('.shot img').evaluate('e => e.naturalWidth / e.naturalHeight')
        assert abs(shape - 9 / 16) < .01, shape
        expect(review.get_by_role('button', name='Confirmer et préparer la publication')).to_have_count(0)
        expect(review).to_contain_text('Le format Story se télécharge.')
        page.screenshot(path=str(OUT / f'story-{width}.png'))
        review.get_by_role('button', name='Confirmer pour plus tard').click()
        confirmed = page.get_by_role('dialog', name='Affiche confirmée')
        expect(confirmed.get_by_role('link', name='Télécharger le PNG')).to_be_visible()
        expect(confirmed.get_by_role('link', name='Publier sur ma Page')).to_have_count(0)
        confirmed.get_by_role('button', name='Fermer').click()
        frame = page.locator('.free-result .chat-poster').first.evaluate('e => e.clientWidth / e.clientHeight')
        assert abs(frame - 9 / 16) < .02, frame
        square, review = made('square', 'Une affiche carrée')
        expect(review).to_contain_text('1080 × 1080 px')
        review.get_by_role('button', name='Confirmer et préparer la publication').click()
        page.wait_for_url('**/#publier-' + square)
        expect(page.get_by_role('heading', name='Publier sur Facebook', exact=True)).to_be_visible()
        asked = page.request.get(free.smoke.ORIGIN + f'/api/facebook/posts/candidates?ids={square},{story}').json()['items']
        assert 'reason' not in asked[0] and asked[1]['reason'] == 'other_format', asked
        page.screenshot(path=str(OUT / f'square-publish-{width}.png'))
        page.goto(free.smoke.ORIGIN + '/#message')
        page.wait_for_url('**/#libre')
        expect(page.get_by_role('button', name='Message', exact=True)).to_have_count(0)
        page.emulate_media(reduced_motion='reduce')
        assert page.locator('html').evaluate("e => getComputedStyle(e).scrollBehavior") == 'auto'
        assert not errors, errors
    finally:
        ctx.close()


if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    free.walk = walk
    free.run(tuple(map(int, sys.argv[1:])) or (1366, 390))
