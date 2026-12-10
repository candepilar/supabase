UPDATE empleos SET rubro = 'Salud'
WHERE rubro IN ('Otros', 'Servicios') AND (
  puesto ILIKE '%médico%' OR puesto ILIKE '%medico%' OR
  puesto ILIKE '%farmacéutico%' OR puesto ILIKE '%farmaceutico%' OR
  puesto ILIKE '%kinesiólogo%' OR puesto ILIKE '%kinesiologo%' OR
  puesto ILIKE '%nutricionista%' OR puesto ILIKE '%cardiólogo%' OR
  puesto ILIKE '%cardiologo%' OR puesto ILIKE '%salud%'
);

UPDATE empleos SET rubro = 'Técnico'
WHERE rubro IN ('Otros', 'Servicios') AND (
  puesto ILIKE '%técnico%' OR puesto ILIKE '%tecnico%' OR
  puesto ILIKE '%celular%' OR puesto ILIKE '%ascensor%' OR
  puesto ILIKE '%plagas%' OR puesto ILIKE '%servicio técnico%'
);

UPDATE empleos SET rubro = 'Seguridad'
WHERE rubro IN ('Otros', 'Servicios') AND (
  puesto ILIKE '%vigilad%' OR puesto ILIKE '%portero%' OR
  puesto ILIKE '%seguridad%' OR puesto ILIKE '%guardia%'
);
