#include "vehicle/prototype_study.hpp"

#include <iostream>
#include <set>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace {
using namespace vehicle::prototype;

void require(bool ok, const std::string& message) {
    if (!ok)
        throw std::runtime_error(message);
}

ConstraintResult constraint(std::string id, ConstraintState state) {
    return {std::move(id), state, ConstraintExecution::Complete, ConstraintIssue::None, "", true, false, {}, {}};
}

SearchCandidate candidate(std::string id, double power, double mass,
                          ConstraintState powerState = ConstraintState::Pass,
                          ConstraintState massState = ConstraintState::Pass,
                          bool omitMass = false) {
    SearchCandidate value;
    value.id = std::move(id);
    value.objectives = {{"power", "W", power}, {"mass", "kg", mass}};
    value.constraints = {constraint("power", powerState)};
    if (!omitMass)
        value.constraints.push_back(constraint("mass", massState));
    return value;
}

SearchRequest request() {
    return {{"power", "mass"},
            {{"power", "W", TargetDirection::Minimize},
             {"mass", "kg", TargetDirection::Minimize}},
            2};
}

std::set<std::string> asSet(const std::vector<std::string>& values) {
    return {values.begin(), values.end()};
}

void knownFront() {
    const std::vector<SearchCandidate> points{
        candidate("a", 10, 10),
        candidate("b", 9, 12),
        candidate("c", 10, 10),
        candidate("d", 12, 12),
        candidate("e", 1, 1, ConstraintState::Fail)};
    const auto result = searchTradeoffs(request(), points);
    require(result.status == SearchStatus::Enumerated,
            "known front is exact for the enumerated surface");
    require(result.front == std::vector<std::string>({"a", "b", "c"}),
            "five-point front must contain the exact tie/non-dominated set");
    require(result.infeasible.size() == 1 &&
                result.infeasible.front().candidateId == "e" &&
                result.infeasible.front().constraintId == "power",
            "impossible point must be filtered by constraint before pareto search");
    require(result.firstConstraint &&
                result.firstConstraint->candidateId == "e" &&
                result.firstConstraint->constraintId == "power",
            "first constraint rejection remains traceable");
    require(asSet(result.front).count("d") == 0 && asSet(result.front).count("e") == 0,
            "dominated and impossible designs cannot enter the front");

    const std::vector<SearchCandidate> unknown{
        candidate("good", 20, 20),
        candidate("unknown", 1, 1, ConstraintState::Pass,
                  ConstraintState::Unknown, true)};
    const auto guarded = searchTradeoffs(request(), unknown);
    require(guarded.front == std::vector<std::string>({"good"}) &&
                guarded.status == SearchStatus::Incomplete,
            "an unknown required constraint cannot be mixed into the front");
    require(!guarded.unresolved.empty() &&
                guarded.unresolved.front().candidateId == "unknown",
            "unknown required data remains explicitly unresolved");

    const SearchRequest refineRequest{
        {"power"},
        {{"power", "W", TargetDirection::Minimize},
         {"mass", "kg", TargetDirection::Minimize}},
        1};
    std::size_t calls = 0;
    SearchRefiner refiner = [&](const SearchCandidate& parent) {
        ++calls;
        require(parent.id == "root", "bounded refinement starts from the current front");
        return std::vector<SearchCandidate>{
            candidate("fine-a", 10, 20),
            candidate("fine-b", 20, 10)};
    };
    const auto refined = searchTradeoffs(
        refineRequest,
        std::vector<SearchCandidate>{candidate("root", 20, 20)}, refiner);
    require(calls == 1 && refined.refinements == 1,
            "refinement callback is called at most once");
    require(refined.front == std::vector<std::string>({"fine-a", "fine-b"}),
            "bounded refinement recomputes the non-dominated set");
    std::cout << "known_front=[a,b,c] excluded=[d,e] refinement_calls=1\n";
}

void allInfeasible() {
    const std::vector<SearchCandidate> points{
        candidate("first", 1, 1, ConstraintState::Fail),
        candidate("second", 2, 2, ConstraintState::Pass,
                  ConstraintState::Fail)};
    const auto result = searchTradeoffs(request(), points);
    require(result.status == SearchStatus::Infeasible,
            "all-infeasible search reports infeasible, not success");
    require(result.front.empty(), "all-infeasible search returns an empty front");
    require(result.firstConstraint &&
                result.firstConstraint->candidateId == "first" &&
                result.firstConstraint->constraintId == "power",
            "all-infeasible search returns the first registered constraint");
    std::cout << "all_infeasible first_constraint=first.power front_size=0\n";
}

} // namespace

int main(int argc, char** argv) {
    if (argc != 2)
        return 2;
    try {
        const std::string name = argv[1];
        if (name == "known_front")
            knownFront();
        else if (name == "all_infeasible")
            allInfeasible();
        else
            return 2;
        std::cout << "prototype_search." << name << " passed\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
