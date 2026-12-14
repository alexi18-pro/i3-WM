// NO usar odoo.define ni @odoo-module en este archivo.

(function () {
    'use strict';

    function ready(fn) {
        if (document.readyState !== 'loading') fn();
        else document.addEventListener('DOMContentLoaded', fn, { once: true });
    }

    ready(function () {
        var $ = window.$ || window.jQuery;
        if (!$) return;

        // Habilita el botón al cargar la ficha
        var $btn = $('#add_to_quote, .js_add_to_quote');
        if ($btn.length) {
            $btn.prop('disabled', false);
        }

        // Mantenerlo sincronizado con los cambios de variante
        $(document).on('combination_changed', 'form#product_details', function (ev, $parent, combination) {
            var $b = $('#add_to_quote, .js_add_to_quote');
            if (!$b.length) return;

            var disable = !combination ||
                          combination.hasVariant === false ||
                          combination.isCombinationPossible === false;

            $b.prop('disabled', disable);
        });
    });
})();
