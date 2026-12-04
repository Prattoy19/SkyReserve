-- Demo reference data. Safe to re-run; existing records and flight numbers are not duplicated.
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
FROM airplane a WHERE a.registration_no = 'AP-BGY' AND NOT EXISTS (SELECT 1 FROM flight f WHERE f.flight_number = 'PK701')
ON CONFLICT (flight_number, scheduled_departure) DO NOTHING;

INSERT INTO flight(flight_number, airplane_id, departure_airport, arrival_airport,
                   scheduled_departure, scheduled_arrival, base_price)
SELECT 'PK702', a.airplane_id, 'JFK', 'KHI',
       CURRENT_TIMESTAMP + INTERVAL '16 days', CURRENT_TIMESTAMP + INTERVAL '16 days 14 hours 30 minutes', 820.00
FROM airplane a WHERE a.registration_no = 'AP-BGY' AND NOT EXISTS (SELECT 1 FROM flight f WHERE f.flight_number = 'PK702')
ON CONFLICT (flight_number, scheduled_departure) DO NOTHING;

INSERT INTO flight(flight_number, airplane_id, departure_airport, arrival_airport,
                   scheduled_departure, scheduled_arrival, base_price)
SELECT 'EK607', a.airplane_id, 'KHI', 'DXB',
       CURRENT_TIMESTAMP + INTERVAL '10 days', CURRENT_TIMESTAMP + INTERVAL '10 days 2 hours 30 minutes', 220.00
FROM airplane a WHERE a.registration_no = 'AP-BLC' AND NOT EXISTS (SELECT 1 FROM flight f WHERE f.flight_number = 'EK607')
ON CONFLICT (flight_number, scheduled_departure) DO NOTHING;

-- Expanded demonstration schedules covering all six supported airports.
-- Each flight number is inserted only once, making this section rerunnable.
INSERT INTO flight(flight_number, airplane_id, departure_airport, arrival_airport,
                   scheduled_departure, scheduled_arrival, base_price)
SELECT v.flight_number, a.airplane_id, v.origin, v.destination,
       date_trunc('day', CURRENT_TIMESTAMP) + v.day_offset * INTERVAL '1 day'
           + v.departure_hour * INTERVAL '1 hour',
       date_trunc('day', CURRENT_TIMESTAMP) + v.day_offset * INTERVAL '1 day'
           + v.departure_hour * INTERVAL '1 hour' + v.duration::interval,
       v.base_price
FROM (VALUES
('EK608','AP-BLC','DXB','KHI',2,8,'2 hours 30 minutes',220.00),
('CX701','AP-BLC','KHI','HKG',4,9,'5 hours',390.00),
('CX702','AP-BLC','HKG','KHI',6,10,'5 hours',390.00),
('SQ701','AP-BLC','KHI','SIN',8,8,'6 hours',420.00),
('SQ702','AP-BLC','SIN','KHI',10,9,'6 hours',420.00),
('CX711','AP-BLC','HKG','SIN',12,8,'4 hours',280.00),
('CX712','AP-BLC','SIN','HKG',14,9,'4 hours',280.00),
('EK611','AP-BLC','SIN','DXB',16,8,'7 hours',450.00),
('EK612','AP-BLC','DXB','SIN',18,9,'7 hours',450.00),
('BA201','AP-BLC','DXB','LHR',20,8,'7 hours',510.00),
('BA202','AP-BLC','LHR','DXB',22,9,'7 hours',510.00),
('PK703','AP-BLC','KHI','LHR',24,8,'8 hours',590.00),
('PK704','AP-BGY','LHR','KHI',2,10,'8 hours',590.00),
('BA101','AP-BGY','LHR','JFK',4,9,'8 hours',650.00),
('BA102','AP-BGY','JFK','LHR',6,10,'7 hours',650.00),
('EK901','AP-BGY','DXB','JFK',8,9,'14 hours',780.00),
('EK902','AP-BGY','JFK','DXB',10,10,'12 hours',780.00),
('CX801','AP-BGY','HKG','JFK',12,9,'15 hours',820.00),
('CX802','AP-BGY','JFK','HKG',14,10,'16 hours',820.00),
('SQ801','AP-BGY','SIN','JFK',16,9,'18 hours',850.00),
('SQ802','AP-BGY','JFK','SIN',18,10,'19 hours',850.00),
('PK705','AP-BGY','KHI','HKG',20,9,'5 hours',390.00),
('PK706','AP-BGY','HKG','KHI',22,10,'5 hours',390.00),
('PK707','AP-BGY','KHI','SIN',24,9,'6 hours',420.00),
('EK609','AP-BLC','KHI','DXB',11,10,'2 hours 30 minutes',220.00),
('EK610','AP-BLC','DXB','KHI',4,12,'2 hours 30 minutes',220.00),
('CX703','AP-BLC','HKG','KHI',8,10,'5 hours',390.00),
('CX704','AP-BLC','KHI','HKG',6,12,'5 hours',390.00),
('SQ703','AP-BLC','SIN','KHI',12,10,'6 hours',420.00),
('SQ704','AP-BLC','KHI','SIN',10,12,'6 hours',420.00),
('CX713','AP-BLC','HKG','SIN',14,10,'4 hours',280.00),
('CX714','AP-BLC','SIN','HKG',16,10,'4 hours',280.00),
('EK613','AP-BLC','SIN','DXB',17,12,'7 hours',450.00),
('EK614','AP-BLC','DXB','SIN',19,12,'7 hours',450.00),
('BA203','AP-BLC','DXB','LHR',21,12,'7 hours',510.00),
('BA204','AP-BLC','LHR','DXB',23,12,'7 hours',510.00),
('PK708','AP-BLC','KHI','LHR',26,12,'8 hours',590.00),
('PK709','AP-BLC','LHR','KHI',4,12,'8 hours',590.00),
('BA103','AP-BGY','LHR','JFK',6,12,'8 hours',650.00),
('BA104','AP-BGY','JFK','LHR',8,12,'7 hours',650.00),
('EK903','AP-BGY','DXB','JFK',10,12,'14 hours',780.00),
('EK904','AP-BGY','JFK','DXB',12,12,'12 hours',780.00),
('CX803','AP-BGY','HKG','JFK',14,12,'15 hours',820.00),
('CX804','AP-BGY','JFK','HKG',16,12,'16 hours',820.00),
('SQ803','AP-BGY','SIN','JFK',18,12,'18 hours',850.00),
('SQ804','AP-BGY','JFK','SIN',20,12,'19 hours',850.00),
('PK710','AP-BGY','KHI','HKG',22,12,'5 hours',390.00),
('PK711','AP-BGY','HKG','KHI',24,12,'5 hours',390.00),
('PK712','AP-BGY','KHI','SIN',26,12,'6 hours',420.00),
('PK713','AP-BGY','KHI','JFK',16,12,'12 hours 30 minutes',850.00),
('PK714','AP-BGY','JFK','KHI',18,12,'14 hours 30 minutes',820.00)
) AS v(flight_number, registration, origin, destination,
        day_offset, departure_hour, duration, base_price)
JOIN airplane a ON a.registration_no = v.registration
WHERE NOT EXISTS (
    SELECT 1 FROM flight f WHERE f.flight_number = v.flight_number
)
ON CONFLICT (flight_number, scheduled_departure) DO NOTHING;

COMMIT;
