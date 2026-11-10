-- Demo reference data. Safe to re-run for airports, models, airplanes, and seats.
-- Flight timestamps are generated relative to now(), so the demo flights remain upcoming.
BEGIN;

INSERT INTO airport(airport_code, name, city, country, timezone) VALUES
('JFK', 'John F. Kennedy International', 'New York', 'USA', 'America/New_York'),
('LHR', 'Heathrow', 'London', 'UK', 'Europe/London'),
('DXB', 'Dubai International', 'Dubai', 'UAE', 'Asia/Dubai'),
('HKG', 'Hong Kong International', 'Hong Kong', 'China', 'Asia/Hong_Kong'),
('SIN', 'Changi Airport', 'Singapore', 'Singapore', 'Asia/Singapore'),
('KHI', 'Jinnah International', 'Karachi', 'Pakistan', 'Asia/Karachi')
ON CONFLICT (airport_code) DO NOTHING;

INSERT INTO aircraft_model(model_name, manufacturer, seat_capacity, business_seats, first_seats) VALUES
('A320-200', 'Airbus', 180, 12, 0),
('B777-300', 'Boeing', 396, 42, 8),
('A380-800', 'Airbus', 525, 60, 14)
ON CONFLICT (model_name) DO NOTHING;

INSERT INTO airplane(model_id, registration_no, manufacture_year)
SELECT model_id, 'AP-BLC', 2015 FROM aircraft_model WHERE model_name = 'A320-200'
ON CONFLICT (registration_no) DO NOTHING;
INSERT INTO airplane(model_id, registration_no, manufacture_year)
SELECT model_id, 'AP-BGY', 2018 FROM aircraft_model WHERE model_name = 'B777-300'
ON CONFLICT (registration_no) DO NOTHING;

INSERT INTO seat(airplane_id, seat_number, seat_class)
SELECT a.airplane_id,
       ((gs.n - 1) / 6 + 1)::TEXT || (ARRAY['A','B','C','D','E','F'])[((gs.n - 1) % 6) + 1],
       CASE
         WHEN gs.n <= m.first_seats THEN 'first'
         WHEN gs.n <= m.first_seats + m.business_seats THEN 'business'
         ELSE 'economy'
       END
FROM airplane a
JOIN aircraft_model m ON m.model_id = a.model_id
CROSS JOIN LATERAL generate_series(1, m.seat_capacity) AS gs(n)
ON CONFLICT (airplane_id, seat_number) DO NOTHING;

INSERT INTO flight(flight_number, airplane_id, departure_airport, arrival_airport,
                   scheduled_departure, scheduled_arrival, base_price)
SELECT 'PK701', a.airplane_id, 'KHI', 'JFK',
       CURRENT_TIMESTAMP + INTERVAL '14 days', CURRENT_TIMESTAMP + INTERVAL '14 days 12 hours 30 minutes', 850.00
FROM airplane a WHERE a.registration_no = 'AP-BGY'
ON CONFLICT (flight_number, scheduled_departure) DO NOTHING;

INSERT INTO flight(flight_number, airplane_id, departure_airport, arrival_airport,
                   scheduled_departure, scheduled_arrival, base_price)
SELECT 'PK702', a.airplane_id, 'JFK', 'KHI',
       CURRENT_TIMESTAMP + INTERVAL '16 days', CURRENT_TIMESTAMP + INTERVAL '16 days 14 hours 30 minutes', 820.00
FROM airplane a WHERE a.registration_no = 'AP-BGY'
ON CONFLICT (flight_number, scheduled_departure) DO NOTHING;

INSERT INTO flight(flight_number, airplane_id, departure_airport, arrival_airport,
                   scheduled_departure, scheduled_arrival, base_price)
SELECT 'EK607', a.airplane_id, 'KHI', 'DXB',
       CURRENT_TIMESTAMP + INTERVAL '10 days', CURRENT_TIMESTAMP + INTERVAL '10 days 2 hours 30 minutes', 220.00
FROM airplane a WHERE a.registration_no = 'AP-BLC'
ON CONFLICT (flight_number, scheduled_departure) DO NOTHING;

COMMIT;
