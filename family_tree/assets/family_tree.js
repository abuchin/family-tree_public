/*
 * Browser-side behaviour for the Tree, registered as Dash clientside callbacks
 * (see family_tree/app.py).  Kept in an asset file so it is plain JavaScript that
 * ships inside the package.
 */
window.dash_clientside = Object.assign({}, window.dash_clientside, {
  family_tree: {

    // Pan and zoom the graph so a selected node is centred.
    panTo: function (position) {
      var none = window.dash_clientside.no_update;
      if (!position) return [none, none];
      var graphDiv = document.getElementById('family-graph');
      var w = graphDiv ? graphDiv.clientWidth : 1000;
      var h = graphDiv ? graphDiv.clientHeight : 800;
      var zoom = 1.5;
      return [
        {x: Math.round(w / 2 - position.x * zoom), y: Math.round(h / 2 - position.y * zoom)},
        zoom
      ];
    },

    // Hover: dim everything except the hovered person's immediate family (parents, spouses,
    // children, siblings -- reached through the family hub nodes).  Cytoscape has no mouse-out
    // property for Dash, and doing this here avoids a server round trip per hover.
    hover: function (_) {
      var el = document.getElementById('family-graph');
      var tries = 0;

      function attach() {
        var cy = el && el._cyreg && el._cyreg.cy;
        if (!cy) {                               // the graph is created a moment after the page loads
          if (tries++ < 100) setTimeout(attach, 100);
          return;
        }
        if (cy.__hoverBound) return;
        cy.__hoverBound = true;

        cy.on('mouseover', 'node', function (e) {
          var n = e.target;
          if (n.hasClass('fam-node')) return;
          var fams = n.connectedEdges().connectedNodes('.fam-node');
          var edges = fams.connectedEdges();
          var related = n.union(fams).union(edges.connectedNodes());
          cy.batch(function () {
            cy.elements().addClass('dimmed');
            related.removeClass('dimmed').addClass('related');
            edges.removeClass('dimmed').addClass('related-edge');
            n.addClass('hovered');
          });
        });

        function clearHover() {
          cy.batch(function () {
            cy.elements().removeClass('dimmed related related-edge hovered');
          });
        }
        cy.on('mouseout', 'node', clearHover);

        // Leaving the graph altogether (e.g. a fast flick to a sidebar button) is not always
        // reported as a node mouse-out, so clear when the pointer leaves the container.
        el.addEventListener('mouseleave', clearHover);

        // Cytoscape throttles mouse events, so after a fast sweep the final mouse-out can be
        // dropped and the highlight would linger until the next move.  A trailing check clears
        // it once the pointer has left the hovered node.
        var settle = null, last = null;
        el.addEventListener('mousemove', function (ev) {
          last = ev;
          clearTimeout(settle);
          settle = setTimeout(function () {
            var hovered = cy.elements('.hovered');
            if (!hovered.length || !last) return;
            var box = hovered.renderedBoundingBox({includeLabels: false});
            var rect = el.getBoundingClientRect();
            var x = last.clientX - rect.left, y = last.clientY - rect.top;
            if (x < box.x1 || x > box.x2 || y < box.y1 || y > box.y2) clearHover();
          }, 80);
        });
      }

      attach();
      return window.dash_clientside.no_update;
    },

    // Language: show each person's name in the chosen language on the tree, and set the page's
    // language and title.  Every node carries label_en and label_ru, so nothing is rebuilt and
    // the pan, zoom and highlights are untouched.
    setLanguage: function (lang) {
      var titles = {en: 'Family Tree', ru: 'Семейное древо'};
      if (!titles[lang]) lang = 'en';
      document.documentElement.lang = lang;
      document.title = titles[lang];

      var el = document.getElementById('family-graph');
      var tries = 0;

      function apply() {
        var cy = el && el._cyreg && el._cyreg.cy;
        if (!cy) {
          if (tries++ < 100) setTimeout(apply, 100);
          return;
        }
        cy.batch(function () {
          cy.nodes().forEach(function (n) {
            var label = n.data('label_' + lang);
            if (label) n.data('label', label);
          });
        });
      }

      apply();
      return window.dash_clientside.no_update;
    },

    // Ring the selected people with their Timeline/Map colour.  These are Cytoscape "bypass"
    // styles, so they sit on top of the stylesheet and survive search/issue highlighting.
    colors: function (colors) {
      var el = document.getElementById('family-graph');
      var tries = 0;

      function apply() {
        var cy = el && el._cyreg && el._cyreg.cy;
        if (!cy) {
          if (tries++ < 100) setTimeout(apply, 100);
          return;
        }
        cy.batch(function () {
          cy.nodes().removeStyle('border-color border-width');
          Object.keys(colors || {}).forEach(function (id) {
            var n = cy.getElementById(id);
            if (n.length) n.style({'border-color': colors[id], 'border-width': 6});
          });
        });
      }

      apply();
      return window.dash_clientside.no_update;
    },
  },
});
