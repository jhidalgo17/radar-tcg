# Catálogo maestro de Radar TCG

El robot escribe tres ficheros en docs/data. precios.json contiene las ofertas, el precio mínimo y la confianza. maestro.json contiene los productos por clave, las firmas que permiten recuperar una clave cuando cambian todas las URL y las parejas que se parecen visualmente en review. fotos.json conserva huellas y etiquetas de envase, sin guardar imágenes ni transcripciones completas.

## Comprobar un duplicado

1. Abrir la ficha y desplegar «Identificación del producto». El botón «Reportar duplicado» prepara un borrador público en GitHub. Revisarlo antes de publicar.
2. Buscar la clave en maestro.json y comparar los títulos originales de precios.json. En review, distance es la distancia de Hamming y merged indica si se unieron. Una distancia pequeña también puede indicar una foto genérica de tienda.
3. Confirmar idioma, modelo, cantidad, estado y GTIN en las tiendas. Para reglas generales, modificar product_family en scripts/common.py y añadir una prueba con un caso positivo y otro incompatible. Para correcciones manuales, docs/data/agrupar.json relaciona URL exacta de variante con clave. Las asignaciones manuales prevalecen.
4. Ejecutar python -m pytest -q tests. El informe MASTER usa el catálogo disponible en el repositorio. La simulación sin etiquetas internas puede diferir del catálogo publicado.

## Límites

Cada ciclo completo intenta hasta 120 imágenes y aplica OCR a un máximo de 10. Se priorizan las ofertas disponibles en castellano. El plazo de 38 segundos limita la admisión de trabajo nuevo. Las imágenes se vuelven a analizar tras 30 días y los fallos se reintentan a partir del día siguiente.

La comparación usa pHash y color. Hasta seis bits de diferencia se registran para revisar, hasta tres pueden fusionarse con datos de producto compatibles y evidencia textual adicional. El OCR solo conserva etiquetas seleccionadas y no confirma por sí solo el modelo. No se asigna un precio de un modelo sin confirmar a otro concreto.

La confianza es una valoración cualitativa de la agrupación. Los precios inferiores al 30 % o superiores al 400 % de la mediana de al menos tres tiendas distintas adicionales se marcan para revisión. Siguen en el detalle y quedan fuera del mínimo y de nuevas alertas. Las claves antiguas con un único destino se mantienen como alias.
